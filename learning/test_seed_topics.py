from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase
from unittest.mock import patch
from django.urls import reverse
from django.utils import timezone

from learning.management.commands.seed_topics import BANK, _validate_bank
from learning.models import AnswerOption, Question, QuizAttempt, Skill, StudentAnswer, Subject, Topic
from learning.services.adaptation import select_adaptive_questions


class QuadraticBankTests(SimpleTestCase):
    def test_bank_has_three_skills_and_checked_answers(self):
        _validate_bank()
        self.assertEqual([skill["name"] for skill in BANK], [
            "Неполные квадратные уравнения",
            "Дискриминант",
            "Теорема Виета",
        ])
        questions = [item for skill in BANK for item in skill["questions"]]
        self.assertEqual(len(questions), 18)
        self.assertEqual(len({item["text"] for item in questions}), 18)
        vieta_roots = next(
            item for item in BANK[2]["questions"]
            if item["text"].startswith("По теореме Виета")
        )
        self.assertIn("x² − 8x + 15 = 0", vieta_roots["text"])
        self.assertEqual(vieta_roots["correct"], "x = 3 и x = 5")
        repeated_equation = "x² − 5x + 6 = 0"
        repeated = [item["text"] for item in questions if repeated_equation in item["text"]]
        self.assertEqual(repeated, [
            "Найди дискриминант уравнения x² − 5x + 6 = 0.",
            "Найди все действительные корни уравнения x² − 5x + 6 = 0.",
        ])
        for item in questions:
            answers = [item["correct"], *item["wrongs"]]
            self.assertEqual(len(answers), 4)
            self.assertEqual(len(set(answers)), 4)
            self.assertTrue(item["explanation"].strip())


class SeedExtraTopicsTests(TestCase):
    def test_command_creates_topic_and_a_five_question_quiz(self):
        call_command("seed_topics")
        topic = Topic.objects.get(name="Квадратные уравнения")
        skills = list(topic.skills.order_by("order", "pk"))
        self.assertEqual([skill.name for skill in skills], [
            "Неполные квадратные уравнения",
            "Дискриминант",
            "Теорема Виета",
        ])
        self.assertEqual([skill.questions.count() for skill in skills], [6, 6, 6])
        questions = Question.objects.filter(skill__topic=topic)
        self.assertEqual(questions.count(), 18)
        for question in questions:
            self.assertEqual(question.difficulty, 1)
            options = list(question.options.order_by("order", "pk"))
            self.assertEqual(len(options), 4)
            self.assertEqual(sum(option.is_correct for option in options), 1)
            self.assertEqual(len({option.text for option in options}), 4)

        user = User.objects.create_user(username="quadratic", password="StrongPass123")
        selected = select_adaptive_questions(user, topic)
        self.assertEqual(len(selected), 5)
        self.assertEqual(len({question.pk for question in selected}), 5)
        self.assertTrue(all(question.skill.topic_id == topic.pk for question in selected))

        self.client.force_login(user)
        response = self.client.post(reverse("learning:start_quiz", args=[topic.pk]))
        attempt = QuizAttempt.objects.get(user=user, topic=topic)
        self.assertRedirects(response, reverse("learning:quiz_detail", args=[attempt.pk]))
        self.assertEqual(attempt.assigned_questions.count(), 5)

    def test_second_run_does_not_create_duplicates(self):
        call_command("seed_topics")
        before = self._counts()
        call_command("seed_topics")
        self.assertEqual(self._counts(), before)
        self.assertEqual(Question.objects.filter(skill__topic__name="Квадратные уравнения").count(), 18)
        self.assertEqual(Skill.objects.filter(topic__name="Квадратные уравнения").count(), 3)

    def test_existing_record_is_not_overwritten_when_it_differs(self):
        call_command("seed_topics")
        question = Question.objects.get(text=BANK[0]["questions"][0]["text"])
        question.explanation = "Испорченное объяснение"
        question.save(update_fields=["explanation"])
        with self.assertRaises(CommandError):
            call_command("seed_topics")
        question.refresh_from_db()
        self.assertEqual(question.explanation, "Испорченное объяснение")
        self.assertEqual(Question.objects.count(), 18)

    def test_failed_run_does_not_leave_a_partial_topic(self):
        subject = Subject.objects.create(name="Математика", slug="matematika", description="Уже заполнено")
        with patch(
            "learning.management.commands.seed_topics._verify",
            side_effect=CommandError("остановка"),
        ):
            with self.assertRaises(CommandError):
                call_command("seed_topics")
        subject.refresh_from_db()
        self.assertEqual(subject.description, "Уже заполнено")
        self.assertFalse(Topic.objects.filter(name="Квадратные уравнения").exists())
        self.assertEqual(Question.objects.count(), 0)
        self.assertEqual(AnswerOption.objects.count(), 0)
        self.assertEqual(QuizAttempt.objects.count(), 0)
        self.assertEqual(StudentAnswer.objects.count(), 0)

    def test_linear_questions_and_answer_history_stay_unchanged(self):
        subject = Subject.objects.create(name="Математика", slug="matematika", description="Уже заполнено")
        topic = Topic.objects.create(
            subject=subject,
            name="Линейные уравнения",
            slug="lineynye-uravneniya",
            description="Сохранённая тема",
        )
        call_command("seed_linear_equations")
        linear_question = Question.objects.filter(skill__topic=topic).order_by("pk").first()
        option = linear_question.options.get(is_correct=True)
        user = User.objects.create_user(username="historian", password="StrongPass123")
        attempt = QuizAttempt.objects.create(
            user=user,
            topic=topic,
            is_completed=True,
            completed_at=timezone.now(),
        )
        StudentAnswer.objects.create(
            quiz_attempt=attempt,
            question=linear_question,
            answer=option,
            confidence="high",
            is_correct=True,
        )
        before = self._linear_snapshot()
        attempts_before = tuple(
            QuizAttempt.objects.order_by("pk").values_list("pk", "user_id", "topic_id", "is_completed")
        )
        call_command("seed_topics")
        self.assertEqual(self._linear_snapshot(), before)
        self.assertEqual(
            tuple(QuizAttempt.objects.order_by("pk").values_list("pk", "user_id", "topic_id", "is_completed")),
            attempts_before,
        )
        self.assertEqual(Question.objects.filter(skill__topic=topic).count(), 68)
        self.assertEqual(Topic.objects.get(pk=topic.pk).description, "Сохранённая тема")
        self.assertEqual(Subject.objects.get(pk=subject.pk).description, "Уже заполнено")
        self.assertEqual(Topic.objects.get(name="Квадратные уравнения").subject_id, subject.pk)
        self.assertEqual(Question.objects.filter(skill__topic__name="Квадратные уравнения").count(), 18)

    def _counts(self):
        return (
            Subject.objects.count(),
            Topic.objects.count(),
            Skill.objects.count(),
            Question.objects.count(),
            AnswerOption.objects.count(),
        )

    def _linear_snapshot(self):
        questions = tuple(
            Question.objects.filter(skill__topic__name="Линейные уравнения")
            .order_by("pk")
            .values_list("pk", "skill_id", "text", "explanation", "difficulty")
        )
        options = tuple(
            AnswerOption.objects.filter(question__skill__topic__name="Линейные уравнения")
            .order_by("pk")
            .values_list("pk", "question_id", "text", "is_correct", "order")
        )
        answers = tuple(
            StudentAnswer.objects.order_by("pk").values_list(
                "pk",
                "quiz_attempt_id",
                "question_id",
                "answer_id",
                "confidence",
                "is_correct",
            )
        )
        return questions, options, answers
