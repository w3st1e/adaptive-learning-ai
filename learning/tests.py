from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from learning.models import (
    AnswerOption,
    AttemptQuestion,
    Question,
    QuizAttempt,
    Skill,
    StudentAnswer,
    Subject,
    Topic,
)


class StudyPageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="pupil", password="StrongPass123")
        self.client.force_login(self.user)

    def test_empty_topic_list(self):
        response = self.client.get(reverse("learning:start"))
        self.assertContains(response, "Тем пока нет")

    def test_topics_are_grouped_and_post_to_start_quiz(self):
        math = Subject.objects.create(name="Математика", slug="math")
        algebra = Topic.objects.create(subject=math, name="Алгебра", slug="algebra")
        response = self.client.get(reverse("learning:start"))
        self.assertContains(response, "Математика")
        self.assertContains(response, "Алгебра")
        self.assertContains(
            response,
            reverse("learning:start_quiz", args=[algebra.pk]),
        )
        self.assertContains(response, "Начать тест")

    def test_unfinished_attempt_offers_continue_without_new_quiz(self):
        math = Subject.objects.create(name="Математика", slug="math-open")
        topic = Topic.objects.create(subject=math, name="Линейная алгебра", slug="linear")
        attempt = QuizAttempt.objects.create(user=self.user, topic=topic, is_completed=False)
        response = self.client.get(reverse("learning:start"))
        self.assertContains(response, "Продолжить тест")
        self.assertContains(response, reverse("learning:quiz_detail", args=[attempt.pk]))
        self.assertNotContains(response, reverse("learning:start_quiz", args=[topic.pk]))

    def test_completed_attempt_offers_a_new_quiz(self):
        math = Subject.objects.create(name="Математика", slug="math-done")
        topic = Topic.objects.create(subject=math, name="Дроби", slug="fractions")
        QuizAttempt.objects.create(user=self.user, topic=topic, is_completed=True)
        response = self.client.get(reverse("learning:start"))
        self.assertContains(response, "Начать тест")
        self.assertContains(response, reverse("learning:start_quiz", args=[topic.pk]))
        self.assertNotContains(response, "Продолжить тест")


class QuizDetailTemplateTests(TestCase):
    def test_quiz_form_lists_assigned_questions_without_answers(self):
        user = User.objects.create_user(username="pupil2", password="StrongPass123")
        subject = Subject.objects.create(name="Математика", slug="math-quiz")
        topic = Topic.objects.create(subject=subject, name="Уравнения", slug="equations")
        skill = Skill.objects.create(topic=topic, name="Линейные уравнения")
        first = Question.objects.create(
            skill=skill,
            text="Первый вопрос",
            explanation="Секретное объяснение",
        )
        second = Question.objects.create(skill=skill, text="Второй вопрос")
        AnswerOption.objects.create(question=first, text="Верный вариант", is_correct=True, order=1)
        AnswerOption.objects.create(question=first, text="Другой вариант", order=2)
        attempt = QuizAttempt.objects.create(user=user, topic=topic, mode="confidence")
        AttemptQuestion.objects.create(attempt=attempt, question=second, order=1)
        AttemptQuestion.objects.create(attempt=attempt, question=first, order=2)

        self.client.force_login(user)
        response = self.client.get(reverse("learning:quiz_detail", args=[attempt.pk]))
        content = response.content.decode()

        self.assertContains(response, "Первый вопрос")
        self.assertContains(response, "Верный вариант")
        self.assertContains(response, f'name="answer_{first.pk}"')
        self.assertContains(response, f'name="confidence_{first.pk}"')
        self.assertContains(response, 'value="low"')
        self.assertContains(response, 'value="medium"')
        self.assertContains(response, 'value="high"')
        self.assertContains(response, "Уверен")
        self.assertContains(response, "Сомневаюсь")
        self.assertContains(response, "Угадываю")
        self.assertContains(response, "Здесь нет правильного выбора")
        self.assertNotRegex(content, r"<input\b[^>]*\schecked\b")
        self.assertLess(content.index("Второй вопрос"), content.index("Первый вопрос"))
        self.assertNotContains(response, "Секретное объяснение")
        self.assertNotContains(response, "is_correct")
        self.assertContains(response, reverse("learning:submit_quiz", args=[attempt.pk]))
        self.assertContains(response, "math-text")
        self.assertNotContains(response, "disabled")


class QuizResultsTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner", password="StrongPass123")
        self.other = User.objects.create_user(username="other", password="StrongPass123")
        subject = Subject.objects.create(name="Математика", slug="math-results")
        self.topic = Topic.objects.create(subject=subject, name="Линейная алгебра", slug="linear-results")
        skill = Skill.objects.create(topic=self.topic, name="Уравнения")
        self.question = Question.objects.create(skill=skill, text="Сколько будет 2 + 2?")
        self.correct = AnswerOption.objects.create(question=self.question, text="4", is_correct=True)
        self.wrong = AnswerOption.objects.create(question=self.question, text="5", is_correct=False)
        QuizAttempt.objects.create(
            user=self.other,
            topic=self.topic,
            is_completed=True,
            completed_at=timezone.now(),
        )
        self.attempt = QuizAttempt.objects.create(
            user=self.owner,
            topic=self.topic,
            is_completed=True,
        )
        AttemptQuestion.objects.create(attempt=self.attempt, question=self.question, order=1)
        StudentAnswer.objects.create(
            quiz_attempt=self.attempt,
            question=self.question,
            answer=self.wrong,
            confidence="low",
            is_correct=False,
        )

    def test_owner_sees_saved_result_without_recalculation(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("learning:quiz_results", args=[self.attempt.pk]))
        self.assertContains(response, "Тест 1")
        self.assertNotContains(response, f"Тест {self.attempt.pk}")
        self.assertContains(response, "owner")
        self.assertContains(response, "Линейная алгебра")
        self.assertContains(response, "0%")
        self.assertContains(response, "Правильных ответов: 0 из 1")
        self.assertNotContains(response, "Навыки")
        self.assertContains(response, "Сколько будет 2 + 2?")
        self.assertContains(response, "Твой ответ:")
        self.assertContains(response, "answer-mine")
        self.assertContains(response, "5")
        self.assertContains(response, "Правильный ответ:")
        self.assertContains(response, "answer-right")
        self.assertContains(response, "4")
        self.assertContains(response, "Неверно")
        self.assertContains(response, "is-wrong")
        self.assertContains(response, "Как ты отвечал:")
        self.assertContains(response, "Выбирал наугад")
        self.assertContains(response, "Объяснить ошибку")
        self.assertContains(response, "Для этого вопроса объяснение пока не подготовлено.")
        self.assertNotContains(response, "AI")
        self.assertContains(response, "К моим результатам")
        self.assertContains(response, reverse("learning:results") + "\"")
        self.assertContains(response, reverse("learning:start"))
        self.assertNotContains(response, "Ошибка")

    def test_correct_answer_is_not_repeated(self):
        self.attempt.answers.update(answer=self.correct, is_correct=True)
        self.client.force_login(self.owner)
        response = self.client.get(reverse("learning:quiz_results", args=[self.attempt.pk]))
        self.assertContains(response, "Верно")
        self.assertContains(response, "is-correct")
        self.assertContains(response, "Твой ответ:")
        self.assertContains(response, "answer-right")
        self.assertNotContains(response, "Правильный ответ")
        self.assertNotContains(response, "answer-mine")
        self.assertEqual(response.content.decode().count(">4<"), 1)
        self.assertNotContains(response, "Объяснить ошибку")

    def test_wrong_answer_can_show_the_saved_explanation(self):
        self.question.explanation = "2 + 2 = 4, поэтому ответ 5 не подходит."
        self.question.save(update_fields=["explanation"])
        self.client.force_login(self.owner)
        response = self.client.get(reverse("learning:quiz_results", args=[self.attempt.pk]))
        self.assertContains(response, "explain-panel")
        self.assertContains(response, "2 + 2 = 4, поэтому ответ 5 не подходит.")
        self.assertNotContains(response, "AI")

    def test_previous_result_is_the_last_attempt_on_the_same_topic(self):
        other_topic = Topic.objects.create(
            subject=self.topic.subject,
            name="Дроби",
            slug="fractions-results",
        )
        QuizAttempt.objects.create(
            user=self.owner,
            topic=other_topic,
            is_completed=True,
            completed_at=timezone.now() - timedelta(hours=1),
        )
        earlier = QuizAttempt.objects.create(
            user=self.owner,
            topic=self.topic,
            is_completed=True,
            completed_at=timezone.now() - timedelta(days=1),
        )
        StudentAnswer.objects.create(
            quiz_attempt=earlier,
            question=self.question,
            answer=self.correct,
            confidence="high",
            is_correct=True,
        )
        self.attempt.completed_at = timezone.now()
        self.attempt.save(update_fields=["completed_at"])
        self.client.force_login(self.owner)
        response = self.client.get(reverse("learning:quiz_results", args=[self.attempt.pk]))
        self.assertContains(response, "Предыдущий тест №1:")
        self.assertContains(response, "1 из 1 · 100%")
        self.assertNotContains(response, "Навыки")

    def test_several_skills_are_listed_against_the_same_previous_test(self):
        second_skill = Skill.objects.create(topic=self.topic, name="Перенос слагаемых")
        second_question = Question.objects.create(skill=second_skill, text="Перенеси слагаемое")
        second_option = AnswerOption.objects.create(
            question=second_question,
            text="Готово",
            is_correct=True,
        )
        StudentAnswer.objects.create(
            quiz_attempt=self.attempt,
            question=second_question,
            answer=second_option,
            confidence="medium",
            is_correct=True,
        )
        earlier = QuizAttempt.objects.create(
            user=self.owner,
            topic=self.topic,
            is_completed=True,
            completed_at=timezone.now() - timedelta(days=1),
        )
        StudentAnswer.objects.create(
            quiz_attempt=earlier,
            question=self.question,
            answer=self.correct,
            confidence="high",
            is_correct=True,
        )
        self.attempt.completed_at = timezone.now()
        self.attempt.save(update_fields=["completed_at"])
        self.client.force_login(self.owner)
        response = self.client.get(reverse("learning:quiz_results", args=[self.attempt.pk]))
        self.assertContains(response, "Навыки")
        self.assertContains(response, "Уравнения — 0 из 1")
        self.assertContains(response, "прошлый результат: 1 из 1")
        self.assertContains(response, "Перенос слагаемых — 1 из 1")
        self.assertEqual(response.content.decode().count("прошлый результат"), 1)

    def test_other_user_cannot_open_results(self):
        self.client.force_login(self.other)
        response = self.client.get(reverse("learning:quiz_results", args=[self.attempt.pk]))
        self.assertEqual(response.status_code, 404)

    def test_unfinished_attempt_does_not_reveal_the_correct_answer(self):
        self.attempt.is_completed = False
        self.attempt.save(update_fields=["is_completed"])
        self.client.force_login(self.owner)
        response = self.client.get(reverse("learning:quiz_results", args=[self.attempt.pk]))
        self.assertRedirects(response, reverse("learning:quiz_detail", args=[self.attempt.pk]))


class ResultsHistoryTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner", password="StrongPass123")
        self.other = User.objects.create_user(username="other", password="StrongPass123")
        subject = Subject.objects.create(name="Математика", slug="math-history")
        self.topic = Topic.objects.create(subject=subject, name="Линейные уравнения", slug="equations-history")
        self.hidden = Topic.objects.create(subject=subject, name="Чужая тема", slug="hidden-history")
        skill = Skill.objects.create(topic=self.topic, name="Уравнения")
        question = Question.objects.create(skill=skill, text="Сколько будет 2 + 2?")
        wrong = AnswerOption.objects.create(question=question, text="5", is_correct=False)
        now = timezone.now()
        self.newest = self._attempt(self.owner, self.topic, now, wrong, False)
        self.older = self._attempt(self.owner, self.topic, now - timedelta(hours=2), wrong, False)
        self.foreign = self._attempt(self.other, self.hidden, now, wrong, False)
        self.open_attempt = QuizAttempt.objects.create(
            user=self.owner,
            topic=self.topic,
            is_completed=False,
        )

    def _attempt(self, user, topic, completed_at, option, is_correct):
        attempt = QuizAttempt.objects.create(
            user=user,
            topic=topic,
            is_completed=True,
            completed_at=completed_at,
        )
        QuizAttempt.objects.filter(pk=attempt.pk).update(started_at=completed_at)
        attempt.started_at = completed_at
        StudentAnswer.objects.create(
            quiz_attempt=attempt,
            question=option.question,
            answer=option,
            confidence="high",
            is_correct=is_correct,
        )
        return attempt

    def test_history_lists_only_own_completed_attempts_newest_first(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("learning:results"))
        content = response.content.decode()
        newest_url = reverse("learning:quiz_results", args=[self.newest.pk])
        older_url = reverse("learning:quiz_results", args=[self.older.pk])
        self.assertContains(response, "Линейные уравнения")
        self.assertContains(response, "0 из 1")
        self.assertContains(response, "0%")
        self.assertContains(response, "Тест 2")
        self.assertContains(response, "Тест 1")
        self.assertLess(content.index("Тест 2"), content.index("Тест 1"))
        self.assertContains(response, "Подробнее →")
        self.assertContains(response, "Показаны 1–2 из 2")
        self.assertNotContains(response, "history-pager")
        self.assertLess(content.index(newest_url), content.index(older_url))
        self.assertNotContains(response, "Чужая тема")
        self.assertNotContains(response, reverse("learning:quiz_results", args=[self.foreign.pk]))
        self.assertNotContains(response, reverse("learning:quiz_detail", args=[self.open_attempt.pk]))

    def test_history_pages_ten_attempts(self):
        now = timezone.now()
        oldest = None
        for offset in range(9):
            oldest = self._attempt(
                self.owner,
                self.topic,
                now - timedelta(days=offset + 1),
                self.newest.answers.get().answer,
                False,
            )
        self.client.force_login(self.owner)
        first = self.client.get(reverse("learning:results"))
        second = self.client.get(reverse("learning:results") + "?page=2")
        self.assertEqual(first.content.decode().count("Подробнее"), 10)
        self.assertContains(second, reverse("learning:quiz_results", args=[oldest.pk]) + "?page=2")
        self.assertNotContains(second, reverse("learning:quiz_results", args=[self.newest.pk]))
        self.assertContains(first, "Завершено тестов: 11")
        self.assertContains(first, "Показаны 1–10 из 11")
        self.assertContains(first, "Тест 11")
        self.assertContains(second, "Показаны 11–11 из 11")
        self.assertContains(second, "Тест 1")
        self.assertContains(first, "Далее")
        self.assertContains(second, "Назад")
        self.assertContains(second, 'aria-current="page">2<')

    def test_results_link_returns_to_the_same_history_page(self):
        self.client.force_login(self.owner)
        response = self.client.get(
            reverse("learning:quiz_results", args=[self.older.pk]) + "?page=2"
        )
        self.assertContains(response, "← К моим результатам")
        self.assertContains(response, reverse("learning:results") + "?page=2")

    def test_empty_history_offers_to_start(self):
        user = User.objects.create_user(username="newcomer", password="StrongPass123")
        self.client.force_login(user)
        response = self.client.get(reverse("learning:results"))
        self.assertContains(response, "Здесь появятся твои результаты")
        self.assertContains(response, "Пройди первый тест, чтобы посмотреть ответы")
        self.assertContains(response, "Пройти первый тест")
        self.assertContains(response, reverse("learning:start"))

    def test_same_completion_time_is_sorted_by_id_and_numbers_match_the_detail(self):
        moment = timezone.now() + timedelta(days=1)
        wrong = self.newest.answers.get().answer
        earlier_pk = self._attempt(self.owner, self.topic, moment, wrong, True)
        later_pk = self._attempt(self.owner, self.topic, moment, wrong, False)
        finished_sooner = self._attempt(self.owner, self.topic, moment, wrong, True)
        QuizAttempt.objects.filter(pk=finished_sooner.pk).update(
            started_at=moment + timedelta(days=2),
            completed_at=moment - timedelta(hours=3),
        )
        self.client.force_login(self.owner)
        history = self.client.get(reverse("learning:results"))
        content = history.content.decode()
        later_url = reverse("learning:quiz_results", args=[later_pk.pk])
        earlier_url = reverse("learning:quiz_results", args=[earlier_pk.pk])
        sooner_url = reverse("learning:quiz_results", args=[finished_sooner.pk])
        self.assertLess(content.index(later_url), content.index(earlier_url))
        self.assertLess(content.index(earlier_url), content.index(sooner_url))
        detail = self.client.get(later_url + "?page=1")
        self.assertContains(detail, "Тест 5")
        self.assertContains(history, "Тест 5")
        self.assertContains(detail, reverse("learning:results") + "?page=1")


class IncompleteQuizSubmitTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="solver", password="StrongPass123")
        self.client.force_login(self.user)
        subject = Subject.objects.create(name="Математика", slug="math-submit")
        topic = Topic.objects.create(subject=subject, name="Уравнения", slug="equations-submit")
        skill = Skill.objects.create(topic=topic, name="Линейные уравнения")
        self.attempt = QuizAttempt.objects.create(user=self.user, topic=topic, mode="confidence")
        self.questions = []
        self.options = []
        for number in range(1, 6):
            question = Question.objects.create(skill=skill, text=f"Вопрос {number}")
            option = AnswerOption.objects.create(
                question=question,
                text=f"Ответ {number}",
                is_correct=True,
                order=1,
            )
            AttemptQuestion.objects.create(attempt=self.attempt, question=question, order=number)
            self.questions.append(question)
            self.options.append(option)

    def post_answers(self, payload):
        return self.client.post(
            reverse("learning:submit_quiz", args=[self.attempt.pk]),
            payload,
        )

    def test_incomplete_submit_keeps_the_quiz_page_and_entered_answers(self):
        first, second = self.questions[0], self.questions[1]
        response = self.post_answers({
            f"answer_{first.pk}": self.options[0].pk,
            f"confidence_{first.pk}": "high",
            f"answer_{second.pk}": self.options[1].pk,
        })
        html = response.content.decode()

        self.assertContains(response, "Ответьте на все вопросы перед завершением теста")
        self.assertContains(response, "Вопрос 1")
        self.assertContains(response, "Вопрос 5")
        self.assertNotContains(response, "Not all questions were answered")
        self.assertRegex(
            html,
            rf'name="answer_{first.pk}"\s+value="{self.options[0].pk}"\s+checked',
        )
        self.assertRegex(
            html,
            rf'name="confidence_{first.pk}"\s+value="high"\s+checked',
        )
        self.assertRegex(
            html,
            rf'name="answer_{second.pk}"\s+value="{self.options[1].pk}"\s+checked',
        )
        self.assertNotRegex(
            html,
            rf'name="confidence_{second.pk}"\s+value="(?:high|medium|low)"\s+checked',
        )
        self.assertRegex(
            html,
            rf'class="quiz-card"\s+id="question-{first.pk}"',
        )
        self.assertEqual(html.count('class="quiz-card is-incomplete"'), 4)
        self.assertIn("scrollIntoView", html)
        self.attempt.refresh_from_db()
        self.assertFalse(self.attempt.is_completed)
        self.assertIsNone(self.attempt.completed_at)
        self.assertEqual(StudentAnswer.objects.filter(quiz_attempt=self.attempt).count(), 0)

    def test_complete_submit_saves_answers_only_after_validation(self):
        payload = {}
        for question, option in zip(self.questions, self.options):
            payload[f"answer_{question.pk}"] = option.pk
            payload[f"confidence_{question.pk}"] = "medium"
        response = self.post_answers(payload)
        self.assertRedirects(
            response,
            reverse("learning:quiz_results", args=[self.attempt.pk]),
        )
        self.attempt.refresh_from_db()
        self.assertTrue(self.attempt.is_completed)
        self.assertEqual(StudentAnswer.objects.filter(quiz_attempt=self.attempt).count(), 5)


class QuizSubmissionGuardTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner-guard", password="StrongPass123")
        self.other = User.objects.create_user(username="other-guard", password="StrongPass123")
        subject = Subject.objects.create(name="Математика", slug="math-guard")
        topic = Topic.objects.create(subject=subject, name="Охрана", slug="guard")
        skill = Skill.objects.create(topic=topic, name="Проверка")
        self.questions = []
        self.correct = []
        self.wrong = []
        for number in range(5):
            question = Question.objects.create(skill=skill, text=f"Вопрос {number}")
            correct = AnswerOption.objects.create(
                question=question, text="верно", is_correct=True, order=1,
            )
            wrong = AnswerOption.objects.create(
                question=question, text="неверно", is_correct=False, order=2,
            )
            self.questions.append(question)
            self.correct.append(correct)
            self.wrong.append(wrong)
        self.attempt = QuizAttempt.objects.create(user=self.owner, topic=topic, mode="confidence")
        for order, question in enumerate(self.questions, start=1):
            AttemptQuestion.objects.create(attempt=self.attempt, question=question, order=order)
        self.url = reverse("learning:submit_quiz", args=[self.attempt.pk])

    def payload(self, answer_for_first=None):
        data = {}
        for question, correct in zip(self.questions, self.correct):
            data[f"answer_{question.pk}"] = correct.pk
            data[f"confidence_{question.pk}"] = "high"
        if answer_for_first is not None:
            data[f"answer_{self.questions[0].pk}"] = answer_for_first
            data[f"confidence_{self.questions[0].pk}"] = "low"
        return data

    def test_saved_answer_keeps_correctness_and_confidence(self):
        self.client.force_login(self.owner)
        data = self.payload(self.wrong[0].pk)
        response = self.client.post(self.url, data)
        self.assertRedirects(response, reverse("learning:quiz_results", args=[self.attempt.pk]))
        answers = {
            answer.question_id: answer
            for answer in StudentAnswer.objects.filter(quiz_attempt=self.attempt)
        }
        self.assertFalse(answers[self.questions[0].pk].is_correct)
        self.assertEqual(answers[self.questions[0].pk].confidence, "low")
        self.assertEqual(answers[self.questions[0].pk].answer_id, self.wrong[0].pk)
        for question in self.questions[1:]:
            self.assertTrue(answers[question.pk].is_correct)
            self.assertEqual(answers[question.pk].confidence, "high")

    def test_option_from_another_question_is_rejected(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.url, self.payload(self.correct[1].pk))
        self.assertContains(response, "Invalid data", status_code=400)
        self.attempt.refresh_from_db()
        self.assertFalse(self.attempt.is_completed)
        self.assertEqual(StudentAnswer.objects.filter(quiz_attempt=self.attempt).count(), 0)

    def test_other_user_cannot_open_or_submit_attempt(self):
        self.client.force_login(self.other)
        detail = self.client.get(reverse("learning:quiz_detail", args=[self.attempt.pk]))
        submit = self.client.post(self.url, self.payload())
        self.assertEqual(detail.status_code, 404)
        self.assertEqual(submit.status_code, 404)
        self.attempt.refresh_from_db()
        self.assertFalse(self.attempt.is_completed)

    def test_completed_attempt_cannot_be_submitted_again(self):
        self.client.force_login(self.owner)
        self.client.post(self.url, self.payload())
        before = StudentAnswer.objects.filter(quiz_attempt=self.attempt).count()
        again = self.client.post(self.url, self.payload(self.wrong[0].pk))
        self.assertEqual(again.status_code, 409)
        self.assertEqual(StudentAnswer.objects.filter(quiz_attempt=self.attempt).count(), before)

    def test_post_without_csrf_is_rejected(self):
        from django.test import Client

        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        response = client.post(self.url, self.payload())
        self.assertEqual(response.status_code, 403)
        self.attempt.refresh_from_db()
        self.assertFalse(self.attempt.is_completed)


class AnotherQuizTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner", password="StrongPass123")
        self.other = User.objects.create_user(username="other", password="StrongPass123")
        subject = Subject.objects.create(name="Математика", slug="math-retry")
        self.topic = Topic.objects.create(subject=subject, name="Линейные уравнения", slug="linear-retry")
        self.weak_skill = Skill.objects.create(topic=self.topic, name="Перенос", order=1)
        self.other_skill = Skill.objects.create(topic=self.topic, name="Скобки", order=2)
        self.weak_questions = [
            self._question(self.weak_skill, number)
            for number in range(3)
        ]
        self.other_questions = [
            self._question(self.other_skill, number)
            for number in range(5)
        ]
        self.attempt = QuizAttempt.objects.create(
            user=self.owner,
            topic=self.topic,
            mode="confidence",
            is_completed=True,
            completed_at=timezone.now(),
        )
        self.saved_answers = []
        for order, question in enumerate(self.weak_questions, start=1):
            AttemptQuestion.objects.create(attempt=self.attempt, question=question, order=order)
            option = question.options.get()
            self.saved_answers.append(StudentAnswer.objects.create(
                quiz_attempt=self.attempt,
                question=question,
                answer=option,
                confidence="high",
                is_correct=False,
            ))

    def _question(self, skill, number):
        question = Question.objects.create(skill=skill, text=f"{skill.name} {number}")
        AnswerOption.objects.create(question=question, text=f"Ответ {skill.pk}-{number}", is_correct=True, order=1)
        return question

    def test_finished_results_offer_another_test_for_the_same_topic(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("learning:quiz_results", args=[self.attempt.pk]))
        html = response.content.decode()
        self.assertContains(response, "Пройти ещё один тест")
        self.assertContains(response, "Новые задания с учётом твоих результатов")
        self.assertContains(response, "Вернуться к темам")
        self.assertIn(
            f'action="{reverse("learning:start_quiz", args=[self.topic.pk])}"',
            html,
        )
        self.assertIn('name="return_attempt"', html)
        self.assertIn("csrfmiddlewaretoken", html)
        self.assertLess(html.index("is-wrong"), html.index("Пройти ещё один тест"))

    def test_another_test_uses_finished_results_and_keeps_history(self):
        self.client.force_login(self.owner)
        old_answer_ids = [answer.pk for answer in self.saved_answers]
        response = self.client.post(
            reverse("learning:start_quiz", args=[self.topic.pk]),
            {"return_attempt": self.attempt.pk},
        )
        new_attempt = QuizAttempt.objects.exclude(pk=self.attempt.pk).get()
        self.assertRedirects(response, reverse("learning:quiz_detail", args=[new_attempt.pk]))
        self.assertEqual(new_attempt.user, self.owner)
        self.assertEqual(new_attempt.topic, self.topic)
        self.assertFalse(new_attempt.is_completed)
        assigned = set(new_attempt.assigned_questions.values_list("question_id", flat=True))
        self.assertEqual(len(assigned), 5)
        self.assertTrue(assigned.isdisjoint(question.pk for question in self.weak_questions))
        self.assertTrue(assigned.issubset(question.pk for question in self.other_questions))

        self.attempt.refresh_from_db()
        self.assertTrue(self.attempt.is_completed)
        self.assertIsNotNone(self.attempt.completed_at)
        self.assertEqual(
            list(StudentAnswer.objects.filter(pk__in=old_answer_ids).order_by("pk").values_list(
                "pk", "quiz_attempt_id", "is_correct", "confidence"
            )),
            [(answer.pk, self.attempt.pk, False, "high") for answer in self.saved_answers],
        )
        self.assertEqual(StudentAnswer.objects.filter(quiz_attempt=new_attempt).count(), 0)

    def test_shortage_returns_to_results_without_a_new_attempt(self):
        Question.objects.filter(skill=self.other_skill).delete()
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("learning:start_quiz", args=[self.topic.pk]),
            {"return_attempt": self.attempt.pk},
        )
        self.assertRedirects(
            response,
            reverse("learning:quiz_results", args=[self.attempt.pk]) + "?retry=short",
        )
        page = self.client.get(response.url)
        self.assertContains(page, "Недостаточно вопросов в теме")
        self.assertContains(page, "quiz-errors")
        self.assertContains(page, "Пройти ещё один тест")
        self.assertEqual(QuizAttempt.objects.filter(user=self.owner).count(), 1)
        self.assertEqual(StudentAnswer.objects.filter(quiz_attempt=self.attempt).count(), 3)

    def test_other_user_cannot_open_results_or_continue_someone_elses_attempt(self):
        self.client.force_login(self.other)
        hidden = self.client.get(reverse("learning:quiz_results", args=[self.attempt.pk]))
        self.assertEqual(hidden.status_code, 404)

        response = self.client.post(
            reverse("learning:start_quiz", args=[self.topic.pk]),
            {"return_attempt": self.attempt.pk},
        )
        new_attempt = QuizAttempt.objects.exclude(pk=self.attempt.pk).get()
        self.assertEqual(new_attempt.user, self.other)
        self.assertRedirects(response, reverse("learning:quiz_detail", args=[new_attempt.pk]))
        self.assertNotEqual(response.url, reverse("learning:quiz_results", args=[self.attempt.pk]))
        self.attempt.refresh_from_db()
        self.assertTrue(self.attempt.is_completed)
        self.assertEqual(StudentAnswer.objects.filter(quiz_attempt=self.attempt).count(), 3)
        self.assertEqual(StudentAnswer.objects.filter(quiz_attempt=new_attempt).count(), 0)

    def test_unfinished_attempt_does_not_show_another_test_button(self):
        self.attempt.is_completed = False
        self.attempt.completed_at = None
        self.attempt.save(update_fields=["is_completed", "completed_at"])
        self.client.force_login(self.owner)
        response = self.client.get(reverse("learning:quiz_results", args=[self.attempt.pk]))
        self.assertRedirects(response, reverse("learning:quiz_detail", args=[self.attempt.pk]))
        page = self.client.get(reverse("learning:quiz_detail", args=[self.attempt.pk]))
        self.assertNotContains(page, "Пройти ещё один тест")


class HomeDemoTests(TestCase):
    def test_home_shows_three_static_examples_without_creating_attempts(self):
        before = QuizAttempt.objects.count()
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Решай с пониманием<br>")
        self.assertNotContains(response, "Решай с пониманием.")
        self.assertContains(response, "Отвечай уверенно")
        self.assertNotContains(response, "Разберись в математике увереннее")
        self.assertContains(response, "Реши уравнение: 2(x + 3) = 14")
        self.assertContains(response, "x² − 5x + 6 = 0")
        self.assertContains(response, "50° и 60°")
        self.assertContains(response, "ход решения тебе ещё неясен")
        self.assertContains(response, "по теореме Виета сумма корней должна равняться 5")
        self.assertNotContains(response, "устойчив")
        self.assertContains(response, "насколько уверенно ты применяешь правило суммы углов")
        self.assertNotContains(response, "не ощущается твёрдым")
        self.assertNotContains(response, "сохранятся")
        page = response.content.decode()
        self.assertIn("demo-carousel.js", page)
        self.assertEqual(page.count('<div class="demo-slide">'), 1)
        self.assertEqual(page.count('aria-hidden="true" inert'), 2)
        self.assertIn("Как подбираются задания", page)
        self.assertIn("Когда ответов становится достаточно", page)
        self.assertIn("Подробнее об алгоритме", page)
        self.assertIn("Правильность — только часть картины", page)
        self.assertIn("Практика подстраивается под твои ответы", page)
        self.assertIn("объяснение с помощью ИИ", page)
        self.assertIn("0,8 × ошибка + 0,2 × |правильность − уверенность|", page)
        self.assertIn("(1 + 0 + 0,2) / 3 = 0,4", page)
        self.assertNotIn("не другой коэффициент", page)
        self.assertNotIn("Посмотреть расчёт", page)
        open_text, details = page.split("Подробнее об алгоритме", 1)
        self.assertNotIn("0,8", open_text)
        self.assertNotIn("трёх разных вопросов", open_text)
        self.assertIn("около трёх заданий из пяти", details)
        self.assertIn("Перейти к практике", page)
        self.assertEqual(QuizAttempt.objects.count(), before)
