from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from learning.geometry_figures import FIGURES, render
from learning.management.commands.seed_geometry import BANK, _validate_bank
from learning.models import AnswerOption, Question, QuizAttempt, Skill, StudentAnswer, Subject, Topic
from learning.services.adaptation import select_adaptive_questions


class GeometryFigureTests(SimpleTestCase):
    def test_eighteen_drawings_match_their_conditions(self):
        _validate_bank()
        root = Path(settings.BASE_DIR) / "static"
        self.assertEqual(len(FIGURES), 18)
        for relative, spec in FIGURES.items():
            file_path = root / relative
            self.assertTrue(file_path.is_file(), relative)
            svg = file_path.read_text(encoding="utf-8")
            self.assertEqual(svg, render(spec))
            self.assertNotIn("<script", svg.lower())
            self.assertEqual(svg.count('xmlns="http://www.w3.org/2000/svg"'), 1)
            self.assertNotIn("http://", svg.replace('xmlns="http://www.w3.org/2000/svg"', ""))
            if spec.get("right_at"):
                self.assertEqual(svg.count("right-angle"), 1)
            else:
                self.assertNotIn("right-angle", svg)


class DiagramPathTests(SimpleTestCase):
    def test_only_a_local_svg_path_can_be_shown(self):
        self.assertEqual(Question(diagram="").diagram_static, "")
        self.assertEqual(Question(diagram="geometry/angles-01.svg").diagram_static, "geometry/angles-01.svg")
        self.assertEqual(Question(diagram="../secret.svg").diagram_static, "")
        self.assertEqual(Question(diagram="https://evil.example/a.svg").diagram_static, "")
        self.assertEqual(Question(diagram="/geometry/angles-01.svg").diagram_static, "")


class GeometryQuizDisplayTests(TestCase):
    def test_diagram_appears_between_the_question_and_the_options(self):
        user = User.objects.create_user(username="drawer", password="StrongPass123")
        subject = Subject.objects.create(name="Математика", slug="geometry-display")
        topic = Topic.objects.create(subject=subject, name="Геометрия", slug="geometry-display")
        skill = Skill.objects.create(topic=topic, name="Углы")
        drawn = Question.objects.create(
            skill=skill,
            text="Вопрос с чертежом",
            diagram="geometry/angles-01.svg",
        )
        plain = Question.objects.create(skill=skill, text="Вопрос без чертежа")
        AnswerOption.objects.create(question=drawn, text="70°", is_correct=True, order=1)
        AnswerOption.objects.create(question=plain, text="10", is_correct=True, order=1)
        attempt = QuizAttempt.objects.create(user=user, topic=topic, mode="confidence")
        attempt.assigned_questions.create(question=drawn, order=1)
        attempt.assigned_questions.create(question=plain, order=2)

        self.client.force_login(user)
        response = self.client.get(reverse("learning:quiz_detail", args=[attempt.pk]))
        content = response.content.decode()
        drawn_card = content.split('id="question-')[1]
        self.assertLess(drawn_card.index("Вопрос с чертежом"), drawn_card.index("quiz-diagram"))
        self.assertLess(drawn_card.index("quiz-diagram"), drawn_card.index("Вариант ответа"))
        self.assertIn("/static/geometry/angles-01.svg", content)
        self.assertEqual(content.count("quiz-diagram"), 1)
        self.assertIn("Вопрос без чертежа", content)

        attempt.is_completed = True
        attempt.completed_at = timezone.now()
        attempt.save(update_fields=["is_completed", "completed_at"])
        StudentAnswer.objects.create(
            quiz_attempt=attempt,
            question=drawn,
            answer=drawn.options.get(),
            confidence="high",
            is_correct=True,
        )
        results = self.client.get(reverse("learning:quiz_results", args=[attempt.pk]))
        result_html = results.content.decode()
        self.assertLess(result_html.index("Вопрос с чертежом"), result_html.index("quiz-diagram"))
        self.assertLess(result_html.index("quiz-diagram"), result_html.index("Твой ответ"))


class SeedGeometryTests(TestCase):
    def test_command_creates_topic_and_a_five_question_quiz(self):
        call_command("seed_geometry")
        topic = Topic.objects.get(name="Геометрия")
        self.assertEqual(topic.subject.name, "Математика")
        skills = list(topic.skills.order_by("order", "pk"))
        self.assertEqual([skill.name for skill in skills], [item["name"] for item in BANK])
        self.assertEqual([skill.questions.count() for skill in skills], [6, 6, 6])
        questions = Question.objects.filter(skill__topic=topic)
        self.assertEqual(questions.count(), 18)
        diagrams = set()
        for question in questions:
            self.assertEqual(question.difficulty, 1)
            self.assertTrue(question.diagram_static)
            diagrams.add(question.diagram)
            options = list(question.options.order_by("order", "pk"))
            self.assertEqual(len(options), 4)
            self.assertEqual(sum(option.is_correct for option in options), 1)
        self.assertEqual(len(diagrams), 18)

        user = User.objects.create_user(username="geometer", password="StrongPass123")
        selected = select_adaptive_questions(user, topic)
        self.assertEqual(len(selected), 5)
        self.client.force_login(user)
        response = self.client.post(reverse("learning:start_quiz", args=[topic.pk]))
        attempt = QuizAttempt.objects.get(user=user, topic=topic)
        self.assertRedirects(response, reverse("learning:quiz_detail", args=[attempt.pk]))
        self.assertEqual(attempt.assigned_questions.count(), 5)

    def test_second_run_does_not_create_duplicates(self):
        call_command("seed_geometry")
        before = self._counts()
        call_command("seed_geometry")
        self.assertEqual(self._counts(), before)

    def test_existing_record_is_not_overwritten_when_it_differs(self):
        call_command("seed_geometry")
        question = Question.objects.get(text=BANK[0]["questions"][0]["text"])
        question.diagram = ""
        question.save(update_fields=["diagram"])
        with self.assertRaises(CommandError):
            call_command("seed_geometry")
        question.refresh_from_db()
        self.assertEqual(question.diagram, "")
        self.assertEqual(Question.objects.count(), 18)

    def test_failed_run_does_not_leave_a_partial_topic(self):
        with patch(
            "learning.management.commands.seed_geometry._verify",
            side_effect=CommandError("остановка"),
        ):
            with self.assertRaises(CommandError):
                call_command("seed_geometry")
        self.assertFalse(Topic.objects.filter(name="Геометрия").exists())
        self.assertEqual(Question.objects.count(), 0)

    def test_previous_topics_and_answer_history_stay_unchanged(self):
        subject = Subject.objects.create(name="Математика", slug="matematika", description="Уже заполнено")
        linear = Topic.objects.create(
            subject=subject,
            name="Линейные уравнения",
            slug="lineynye-uravneniya",
            description="Сохранённая тема",
        )
        call_command("seed_linear_equations")
        call_command("seed_topics")
        linear_question = Question.objects.filter(skill__topic=linear).order_by("pk").first()
        user = User.objects.create_user(username="historian", password="StrongPass123")
        attempt = QuizAttempt.objects.create(
            user=user,
            topic=linear,
            is_completed=True,
            completed_at=timezone.now(),
        )
        StudentAnswer.objects.create(
            quiz_attempt=attempt,
            question=linear_question,
            answer=linear_question.options.get(is_correct=True),
            confidence="medium",
            is_correct=True,
        )
        before = self._snapshot()
        call_command("seed_geometry")
        self.assertEqual(self._snapshot(), before)
        self.assertEqual(Subject.objects.get(pk=subject.pk).description, "Уже заполнено")
        self.assertEqual(Topic.objects.get(name="Геометрия").subject_id, subject.pk)
        self.assertEqual(Question.objects.filter(skill__topic__name="Линейные уравнения").count(), 68)
        self.assertEqual(Question.objects.filter(skill__topic__name="Квадратные уравнения").count(), 18)
        self.assertEqual(Question.objects.filter(diagram="").count(), 86)
        self.assertEqual(Question.objects.exclude(diagram="").count(), 18)

    def _counts(self):
        return (
            Subject.objects.count(),
            Topic.objects.count(),
            Skill.objects.count(),
            Question.objects.count(),
            AnswerOption.objects.count(),
        )

    def _snapshot(self):
        questions = tuple(
            Question.objects.exclude(skill__topic__name="Геометрия")
            .order_by("pk")
            .values_list("pk", "skill_id", "text", "explanation", "difficulty", "diagram")
        )
        options = tuple(
            AnswerOption.objects.exclude(question__skill__topic__name="Геометрия")
            .order_by("pk")
            .values_list("pk", "question_id", "text", "is_correct", "order")
        )
        attempts = tuple(
            QuizAttempt.objects.order_by("pk").values_list("pk", "user_id", "topic_id", "is_completed", "mode")
        )
        answers = tuple(
            StudentAnswer.objects.order_by("pk").values_list(
                "pk", "quiz_attempt_id", "question_id", "answer_id", "confidence", "is_correct"
            )
        )
        return questions, options, attempts, answers
