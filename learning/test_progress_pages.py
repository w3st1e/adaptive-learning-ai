from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from learning.models import AnswerOption, Question, QuizAttempt, Skill, StudentAnswer, Subject, Topic
from learning.views import skill_status


class SkillStatusTests(TestCase):
    def test_boundaries(self):
        self.assertEqual(skill_status(None), ("Недостаточно данных", "unknown"))
        self.assertEqual(skill_status(0), ("Хорошо получается", "good"))
        self.assertEqual(skill_status(0.2), ("Хорошо получается", "good"))
        self.assertEqual(skill_status(0.21), ("Стоит закрепить", "review"))
        self.assertEqual(skill_status(0.5), ("Стоит закрепить", "review"))
        self.assertEqual(skill_status(0.51), ("Нужна практика", "practice"))


class SkillProgressPageTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner", password="StrongPass123")
        self.other = User.objects.create_user(username="other", password="StrongPass123")
        subject = Subject.objects.create(name="Математика", slug="math-progress")
        self.topic = Topic.objects.create(subject=subject, name="Квадратные уравнения", slug="quadratic-progress")
        self.practice = Skill.objects.create(topic=self.topic, name="Практика", order=1)
        self.review = Skill.objects.create(topic=self.topic, name="Закрепление", order=2)
        self.good = Skill.objects.create(topic=self.topic, name="Уверенно", order=3)
        self.unknown = Skill.objects.create(topic=self.topic, name="Новый навык", order=4)
        self._score(self.owner, self.practice, [False, False, False], "high")
        self._score(self.owner, self.review, [True, True, False], "high")
        self._score(self.owner, self.good, [True, True, True], "high")
        self._score(self.owner, self.unknown, [False, False], "high")

    def _score(self, user, skill, correctness, confidence):
        attempt = QuizAttempt.objects.create(
            user=user,
            topic=skill.topic,
            is_completed=True,
            completed_at=timezone.now(),
        )
        for number, is_correct in enumerate(correctness):
            question = Question.objects.create(
                skill=skill,
                text=f"{skill.name}-{user.username}-{number}",
                difficulty=1,
            )
            option = AnswerOption.objects.create(question=question, text="вариант", is_correct=is_correct)
            StudentAnswer.objects.create(
                quiz_attempt=attempt,
                question=question,
                answer=option,
                confidence=confidence,
                is_correct=is_correct,
            )

    def test_topic_card_names_the_skill_that_needs_attention(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("learning:start"))
        self.assertContains(response, "Оценено навыков: 3")
        self.assertContains(response, "Сейчас важнее: Практика")
        self.assertContains(response, reverse("learning:topic_skills", args=[self.topic.pk]))

    def test_skills_page_shows_statuses_without_calling_the_score_mastery(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("learning:topic_skills", args=[self.topic.pk]))
        content = response.content.decode()
        self.assertContains(response, "Как оцениваются мои навыки?")
        self.assertContains(response, "условная шкала")
        self.assertContains(response, "не процент освоения")
        self.assertContains(response, "Нужна практика")
        self.assertContains(response, "Стоит закрепить")
        self.assertContains(response, "Хорошо получается")
        self.assertContains(response, "Недостаточно данных")
        self.assertLess(content.index("Практика"), content.index("Закрепление"))
        self.assertLess(content.index("Закрепление"), content.index("Уверенно"))
        self.assertLess(content.index("Уверенно"), content.index("Новый навык"))

    def test_another_user_sees_that_data_is_missing(self):
        self.client.force_login(self.other)
        start = self.client.get(reverse("learning:start"))
        skills = self.client.get(reverse("learning:topic_skills", args=[self.topic.pk]))
        self.assertContains(start, "Пройди несколько тестов, чтобы увидеть прогресс")
        self.assertNotContains(start, "Сейчас важнее")
        self.assertContains(skills, "Недостаточно данных")
        self.assertNotContains(skills, "Нужна практика")
        self.assertNotContains(skills, "Стоит закрепить")
        self.assertNotContains(skills, "Хорошо получается")


class ResultsPaginationTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner", password="StrongPass123")
        self.other = User.objects.create_user(username="other", password="StrongPass123")
        subject = Subject.objects.create(name="Математика", slug="math-pages")
        self.topic = Topic.objects.create(subject=subject, name="Линейные уравнения", slug="linear-pages")
        hidden = Topic.objects.create(subject=subject, name="Чужая тема", slug="hidden-pages")
        skill = Skill.objects.create(topic=self.topic, name="Уравнения")
        question = Question.objects.create(skill=skill, text="Сколько будет 2 + 2?")
        option = AnswerOption.objects.create(question=question, text="5", is_correct=False)
        now = timezone.now()
        self.attempts = [
            self._completed(self.owner, self.topic, option, now - timedelta(minutes=index))
            for index in range(23)
        ]
        self.foreign = self._completed(self.other, hidden, option, now)
        self.open_attempt = QuizAttempt.objects.create(user=self.owner, topic=self.topic, is_completed=False)
        self.url = reverse("learning:results")

    def _completed(self, user, topic, option, started_at):
        attempt = QuizAttempt.objects.create(
            user=user,
            topic=topic,
            is_completed=True,
            completed_at=started_at,
        )
        QuizAttempt.objects.filter(pk=attempt.pk).update(started_at=started_at)
        StudentAnswer.objects.create(
            quiz_attempt=attempt,
            question=option.question,
            answer=option,
            confidence="high",
            is_correct=False,
        )
        return attempt

    def test_twenty_three_attempts_are_split_and_sorted_newest_first(self):
        self.client.force_login(self.owner)
        first = self.client.get(self.url)
        second = self.client.get(f"{self.url}?page=2")
        third = self.client.get(f"{self.url}?page=3")
        self.assertEqual(
            [page.content.decode().count("Подробнее") for page in (first, second, third)],
            [10, 10, 3],
        )
        newest = reverse("learning:quiz_results", args=[self.attempts[0].pk])
        later = reverse("learning:quiz_results", args=[self.attempts[9].pk])
        oldest = reverse("learning:quiz_results", args=[self.attempts[22].pk])
        content = first.content.decode()
        self.assertLess(content.index(newest), content.index(later))
        self.assertContains(first, "Завершено тестов: 23")
        self.assertContains(first, "Показаны 1–10 из 23")
        self.assertContains(second, "Показаны 11–20 из 23")
        self.assertContains(third, "Показаны 21–23 из 23")
        self.assertContains(first, "Далее")
        self.assertContains(first, "?page=2")
        self.assertContains(first, "?page=3")
        self.assertContains(third, oldest + "?page=3")
        self.assertNotContains(third, newest)
        self.assertNotContains(first, "Чужая тема")
        self.assertNotContains(first, reverse("learning:quiz_detail", args=[self.open_attempt.pk]))

    def test_invalid_page_falls_back_without_changing_records(self):
        self.client.force_login(self.owner)
        attempts_before = list(
            QuizAttempt.objects.order_by("pk").values_list("pk", "user_id", "is_completed", "started_at")
        )
        answers_before = list(
            StudentAnswer.objects.order_by("pk").values_list(
                "pk", "quiz_attempt_id", "question_id", "answer_id", "is_correct"
            )
        )
        newest = reverse("learning:quiz_results", args=[self.attempts[0].pk])
        oldest = reverse("learning:quiz_results", args=[self.attempts[22].pk])
        text_page = self.client.get(f"{self.url}?page=abc")
        self.assertEqual(text_page.status_code, 200)
        self.assertContains(text_page, newest)
        for raw in ("0", "-4", "99"):
            response = self.client.get(f"{self.url}?page={raw}")
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, oldest)
        self.client.get(f"{self.url}?page=2")
        self.client.get(f"{self.url}?page=3")
        self.assertEqual(
            list(QuizAttempt.objects.order_by("pk").values_list("pk", "user_id", "is_completed", "started_at")),
            attempts_before,
        )
        self.assertEqual(
            list(StudentAnswer.objects.order_by("pk").values_list(
                "pk", "quiz_attempt_id", "question_id", "answer_id", "is_correct"
            )),
            answers_before,
        )
