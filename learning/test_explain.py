import os
from unittest.mock import Mock, patch

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, SimpleTestCase, TestCase
from django.urls import reverse
from openai import OpenAIError

from learning.models import AnswerOption, AttemptQuestion, Question, QuizAttempt, Skill, StudentAnswer, Subject, Topic
from learning.services.llm import (
    DEFAULT_MODEL,
    INSTRUCTIONS,
    REQUEST_TIMEOUT_SECONDS,
    ExplanationUnavailable,
    explain_mistake,
)
from learning.views import (
    DATABASE_EXPLANATION_MISSING,
    RATE_LIMIT_NOTICE,
    UNAVAILABLE_NOTICE,
)

BASE_DIR = settings.BASE_DIR


def _sample_mistake(**overrides):
    payload = {
        "question_text": "Сколько будет 2 + 2?",
        "selected_text": "5",
        "correct_text": "4",
        "confidence": "Выбирал наугад",
        "reference_explanation": "2 + 2 = 4.",
    }
    payload.update(overrides)
    return payload


class ExplanationServiceTests(SimpleTestCase):
    def test_responses_api_receives_the_mistake_and_the_default_model(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test", "OPENAI_MODEL": ""}, clear=False):
            with patch("learning.services.llm.OpenAI") as openai_cls:
                openai_cls.return_value.responses.create.return_value = Mock(
                    output_text="  2 + 2 равно 4, поэтому 5 не подходит.\n"
                )
                text = explain_mistake(**_sample_mistake())

        self.assertEqual(text, "2 + 2 равно 4, поэтому 5 не подходит.")
        openai_cls.assert_called_once_with(
            api_key="sk-test",
            timeout=REQUEST_TIMEOUT_SECONDS,
            max_retries=0,
        )
        kwargs = openai_cls.return_value.responses.create.call_args.kwargs
        self.assertEqual(kwargs["model"], DEFAULT_MODEL)
        self.assertEqual(kwargs["model"], "gpt-6-luna")
        self.assertEqual(kwargs["timeout"], REQUEST_TIMEOUT_SECONDS)
        self.assertEqual(kwargs["max_output_tokens"], 450)
        self.assertFalse(kwargs["store"])
        self.assertIn("по-русски", kwargs["instructions"])
        self.assertIn("как предположение", kwargs["instructions"])
        prompt = kwargs["input"]
        self.assertIn("Сколько будет 2 + 2?", prompt)
        self.assertIn("Выбранный вариант:\n5", prompt)
        self.assertIn("Правильный вариант:\n4", prompt)
        self.assertIn("Выбирал наугад", prompt)
        self.assertIn("2 + 2 = 4.", prompt)

    def test_instructions_require_plain_text_steps(self):
        self.assertIn("логические шаги", INSTRUCTIONS)
        self.assertIn("Не используй LaTeX, Markdown, HTML и символ обратного слеша.", INSTRUCTIONS)
        self.assertIn("x/2 + x/3 = 5", INSTRUCTIONS)
        self.assertIn("5x/6 = 5", INSTRUCTIONS)
        self.assertIn("x = 6", INSTRUCTIONS)
        self.assertIn("Не повторяй фразу об уверенности ученика", INSTRUCTIONS)
        self.assertIn("как предположение", INSTRUCTIONS)
        self.assertNotIn("\\frac", INSTRUCTIONS)
        self.assertNotIn("\\(", INSTRUCTIONS)

    def test_model_name_comes_from_the_environment(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test", "OPENAI_MODEL": "custom-model"}):
            with patch("learning.services.llm.OpenAI") as openai_cls:
                openai_cls.return_value.responses.create.return_value = Mock(output_text="Коротко и по делу.")
                explain_mistake(**_sample_mistake())
        self.assertEqual(
            openai_cls.return_value.responses.create.call_args.kwargs["model"],
            "custom-model",
        )

    def test_missing_key_does_not_call_the_api(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "   "}, clear=False):
            with patch("learning.services.llm.OpenAI") as openai_cls:
                with self.assertRaises(ExplanationUnavailable) as caught:
                    explain_mistake(**_sample_mistake())
        self.assertEqual(caught.exception.reason, "missing_key")
        openai_cls.assert_not_called()

    def test_api_error_is_reported_without_raising_the_provider_exception(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test"}, clear=False):
            with patch("learning.services.llm.OpenAI") as openai_cls:
                openai_cls.return_value.responses.create.side_effect = OpenAIError("timeout")
                with self.assertRaises(ExplanationUnavailable) as caught:
                    explain_mistake(**_sample_mistake())
        self.assertEqual(caught.exception.reason, "api")

    def test_empty_model_text_is_unavailable(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test"}, clear=False):
            with patch("learning.services.llm.OpenAI") as openai_cls:
                openai_cls.return_value.responses.create.return_value = Mock(output_text="  \n")
                with self.assertRaises(ExplanationUnavailable) as caught:
                    explain_mistake(**_sample_mistake())
        self.assertEqual(caught.exception.reason, "empty")

    def test_blank_reference_is_marked_instead_of_being_invented(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test"}, clear=False):
            with patch("learning.services.llm.OpenAI") as openai_cls:
                openai_cls.return_value.responses.create.return_value = Mock(output_text="Ответ 4.")
                explain_mistake(**_sample_mistake(reference_explanation="  "))
        prompt = openai_cls.return_value.responses.create.call_args.kwargs["input"]
        self.assertIn("Нет эталонного объяснения в базе.", prompt)


class ExplainMistakeViewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user(username="owner", password="StrongPass123")
        self.other = User.objects.create_user(username="other", password="StrongPass123")
        subject = Subject.objects.create(name="Математика", slug="math-explain")
        self.topic = Topic.objects.create(subject=subject, name="Сложение", slug="addition-explain")
        skill = Skill.objects.create(topic=self.topic, name="Сумма")
        self.question = Question.objects.create(
            skill=skill,
            text="Сколько будет 2 + 2?",
            explanation="2 + 2 = 4, поэтому выбранный ответ не подходит.",
        )
        self.correct = AnswerOption.objects.create(question=self.question, text="4", is_correct=True, order=1)
        self.wrong = AnswerOption.objects.create(question=self.question, text="5", is_correct=False, order=2)
        self.attempt = QuizAttempt.objects.create(
            user=self.owner,
            topic=self.topic,
            is_completed=True,
        )
        AttemptQuestion.objects.create(attempt=self.attempt, question=self.question, order=1)
        self.answer = StudentAnswer.objects.create(
            quiz_attempt=self.attempt,
            question=self.question,
            answer=self.wrong,
            confidence="low",
            is_correct=False,
        )
        self.url = reverse("learning:explain_mistake", args=[self.attempt.pk, self.answer.pk])
        self.client.force_login(self.owner)

    def tearDown(self):
        cache.clear()

    def _mock_model(self, text="2 + 2 равно 4."):
        openai_cls = patch("learning.services.llm.OpenAI").start()
        self.addCleanup(patch.stopall)
        openai_cls.return_value.responses.create.return_value = Mock(output_text=text)
        return openai_cls

    def test_results_page_keeps_the_stored_explanation_and_requests_it_safely(self):
        response = self.client.get(reverse("learning:quiz_results", args=[self.attempt.pk]))
        content = response.content.decode()
        self.assertContains(response, self.url)
        self.assertContains(response, "Объяснить ошибку")
        self.assertContains(response, "Готовим объяснение")
        self.assertContains(response, "Объяснение решения")
        self.assertContains(response, "Объяснение от ИИ")
        self.assertContains(response, "data.source")
        self.assertContains(response, "2 + 2 = 4, поэтому выбранный ответ не подходит.")
        self.assertContains(response, "csrfmiddlewaretoken")
        self.assertContains(response, "X-CSRFToken")
        self.assertContains(response, "math-text.js")
        self.assertContains(response, "class=\"math-text\"")
        self.assertContains(response, "textContent")
        self.assertNotContains(response, "innerHTML")
        script = (BASE_DIR / "static" / "js" / "math-text.js").read_text(encoding="utf-8")
        self.assertIn("textContent", script)
        self.assertNotIn("innerHTML", script)
        self.assertIn("math-frac", script)
        self.assertNotContains(response, "AI")
        self.assertNotIn("sk-", content)

    def test_owner_receives_the_model_explanation_for_a_wrong_answer(self):
        openai_cls = self._mock_model("<script>alert(1)</script>\nСумма равна 4.")
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test", "OPENAI_MODEL": ""}, clear=False):
            response = self.client.post(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "explanation": "<script>alert(1)</script>\nСумма равна 4.",
                "source": "model",
                "notice": "",
            },
        )
        kwargs = openai_cls.return_value.responses.create.call_args.kwargs
        self.assertEqual(kwargs["model"], "gpt-6-luna")
        self.assertIn("Сколько будет 2 + 2?", kwargs["input"])
        self.assertIn("Выбранный вариант:\n5", kwargs["input"])
        self.assertIn("Правильный вариант:\n4", kwargs["input"])
        self.assertIn("Выбирал наугад", kwargs["input"])
        self.assertIn("2 + 2 = 4, поэтому выбранный ответ не подходит.", kwargs["input"])

    def test_repeat_request_uses_the_saved_explanation(self):
        openai_cls = self._mock_model("Короткое пояснение.")
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test"}, clear=False):
            first = self.client.post(self.url)
            second = self.client.post(self.url)
        self.assertEqual(first.json()["source"], "model")
        self.assertEqual(second.json()["explanation"], "Короткое пояснение.")
        self.assertEqual(second.json()["source"], "model")
        openai_cls.return_value.responses.create.assert_called_once()

    def test_missing_key_returns_the_stored_explanation(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
            with patch("learning.services.llm.OpenAI") as openai_cls:
                response = self.client.post(self.url)
        openai_cls.assert_not_called()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "explanation": "2 + 2 = 4, поэтому выбранный ответ не подходит.",
                "source": "database",
                "notice": UNAVAILABLE_NOTICE,
            },
        )

    def test_missing_key_and_missing_text_use_the_standard_sentence(self):
        self.question.explanation = ""
        self.question.save(update_fields=["explanation"])
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
            response = self.client.post(self.url)
        self.assertEqual(response.json()["explanation"], DATABASE_EXPLANATION_MISSING)
        self.assertEqual(response.json()["notice"], UNAVAILABLE_NOTICE)

    def test_api_failure_returns_the_stored_explanation_and_does_not_retry_immediately(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test"}, clear=False):
            with patch("learning.services.llm.OpenAI") as openai_cls:
                openai_cls.return_value.responses.create.side_effect = OpenAIError("down")
                first = self.client.post(self.url)
                second = self.client.post(self.url)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json()["source"], "database")
        self.assertEqual(first.json()["notice"], UNAVAILABLE_NOTICE)
        self.assertIn("2 + 2 = 4", first.json()["explanation"])
        self.assertEqual(second.json()["source"], "database")
        openai_cls.return_value.responses.create.assert_called_once()

    def test_rate_limit_stops_another_paid_request(self):
        second_question = Question.objects.create(
            skill=self.question.skill,
            text="Сколько будет 3 + 3?",
            explanation="3 + 3 = 6.",
        )
        second_wrong = AnswerOption.objects.create(question=second_question, text="7", is_correct=False)
        AnswerOption.objects.create(question=second_question, text="6", is_correct=True)
        second_answer = StudentAnswer.objects.create(
            quiz_attempt=self.attempt,
            question=second_question,
            answer=second_wrong,
            confidence="high",
            is_correct=False,
        )
        second_url = reverse("learning:explain_mistake", args=[self.attempt.pk, second_answer.pk])
        openai_cls = self._mock_model("Первое пояснение.")
        with patch("learning.views.EXPLAIN_RATE_LIMIT", 1):
            with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test"}, clear=False):
                first = self.client.post(self.url)
                limited = self.client.post(second_url)
        self.assertEqual(first.json()["source"], "model")
        self.assertEqual(limited.status_code, 429)
        self.assertEqual(limited.json()["source"], "database")
        self.assertEqual(limited.json()["explanation"], "3 + 3 = 6.")
        self.assertEqual(limited.json()["notice"], RATE_LIMIT_NOTICE)
        openai_cls.return_value.responses.create.assert_called_once()

    def test_anonymous_user_is_redirected(self):
        self.client.logout()
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response.url)

    def test_other_user_cannot_explain_the_answer(self):
        self.client.force_login(self.other)
        with patch("learning.services.llm.OpenAI") as openai_cls:
            response = self.client.post(self.url)
        self.assertEqual(response.status_code, 404)
        openai_cls.assert_not_called()

    def test_answer_must_belong_to_the_attempt(self):
        other_attempt = QuizAttempt.objects.create(
            user=self.owner,
            topic=self.topic,
            is_completed=True,
        )
        url = reverse("learning:explain_mistake", args=[other_attempt.pk, self.answer.pk])
        self.assertEqual(self.client.post(url).status_code, 404)

    def test_unfinished_attempt_is_rejected(self):
        self.attempt.is_completed = False
        self.attempt.save(update_fields=["is_completed"])
        with patch("learning.services.llm.OpenAI") as openai_cls:
            response = self.client.post(self.url)
        self.assertEqual(response.status_code, 409)
        self.assertNotIn("explanation", response.json())
        self.assertNotContains(response, "2 + 2 = 4", status_code=409)
        openai_cls.assert_not_called()

    def test_correct_answer_is_rejected(self):
        self.answer.answer = self.correct
        self.answer.is_correct = True
        self.answer.save(update_fields=["answer", "is_correct"])
        with patch("learning.services.llm.OpenAI") as openai_cls:
            response = self.client.post(self.url)
        self.assertEqual(response.status_code, 400)
        openai_cls.assert_not_called()

    def test_get_is_not_allowed(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_post_without_csrf_is_rejected(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        with patch("learning.services.llm.OpenAI") as openai_cls:
            response = client.post(self.url)
        self.assertEqual(response.status_code, 403)
        openai_cls.assert_not_called()

    def test_correct_results_page_has_no_explain_request(self):
        self.answer.answer = self.correct
        self.answer.is_correct = True
        self.answer.save(update_fields=["answer", "is_correct"])
        response = self.client.get(reverse("learning:quiz_results", args=[self.attempt.pk]))
        self.assertNotContains(response, self.url)
        self.assertNotContains(response, "Объяснить ошибку")
