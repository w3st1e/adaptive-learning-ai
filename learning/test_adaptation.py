from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from learning.models import AnswerOption, AttemptQuestion, Question, QuizAttempt, Skill, StudentAnswer, Subject, Topic
from learning.services.adaptation import calculate_skill_weakness, select_adaptive_questions


class AdaptationAlgorithmTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="pupil", password="StrongPass123")
        subject = Subject.objects.create(name="Математика", slug="math-adapt")
        self.topic = Topic.objects.create(
            subject=subject,
            name="Линейные уравнения",
            slug="linear-adapt",
        )
        self.now = timezone.now()

    def make_skill(self, name, order):
        return Skill.objects.create(topic=self.topic, name=name, order=order)

    def make_question(self, skill, number, difficulty=1):
        question = Question.objects.create(
            skill=skill,
            text=f"{skill.name} #{number}",
            difficulty=difficulty,
        )
        AnswerOption.objects.create(question=question, text="вариант", is_correct=True, order=1)
        return question

    def answer(self, user, question, *, is_correct, confidence, answered_at):
        attempt = QuizAttempt.objects.create(
            user=user,
            topic=question.skill.topic,
            is_completed=True,
            completed_at=answered_at,
        )
        student_answer = StudentAnswer.objects.create(
            answer=question.options.get(),
            quiz_attempt=attempt,
            question=question,
            confidence=confidence,
            is_correct=is_correct,
        )
        student_answer.answered_at = answered_at
        student_answer.save(update_fields=["answered_at"])
        return student_answer

    def test_weakness_score_for_every_correctness_and_confidence(self):
        cases = (
            (True, "high", 0.0),
            (True, "medium", 0.1),
            (True, "low", 0.2),
            (False, "low", 0.8),
            (False, "medium", 0.9),
            (False, "high", 1.0),
        )
        for is_correct, confidence, expected in cases:
            with self.subTest(is_correct=is_correct, confidence=confidence):
                skill = self.make_skill(f"{is_correct}-{confidence}", order=1)
                for number in range(3):
                    question = self.make_question(skill, number)
                    self.answer(
                        self.user,
                        question,
                        is_correct=is_correct,
                        confidence=confidence,
                        answered_at=self.now - timedelta(minutes=number),
                    )
                score = calculate_skill_weakness(self.user, skill)
                self.assertAlmostEqual(score, expected)

    def test_weakness_is_unknown_until_three_unique_questions(self):
        skill = self.make_skill("мало данных", order=1)
        repeated = self.make_question(skill, 1)
        second = self.make_question(skill, 2)

        self.assertIsNone(calculate_skill_weakness(self.user, skill))

        self.answer(
            self.user,
            repeated,
            is_correct=False,
            confidence="high",
            answered_at=self.now - timedelta(days=2),
        )
        self.assertIsNone(calculate_skill_weakness(self.user, skill))

        self.answer(
            self.user,
            repeated,
            is_correct=True,
            confidence="low",
            answered_at=self.now - timedelta(days=1),
        )
        self.assertIsNone(calculate_skill_weakness(self.user, skill))

        self.answer(
            self.user,
            second,
            is_correct=True,
            confidence="high",
            answered_at=self.now,
        )
        self.assertIsNone(calculate_skill_weakness(self.user, skill))

    def test_repeated_question_keeps_only_the_latest_answer(self):
        skill = self.make_skill("повторы", order=1)
        repeated = self.make_question(skill, 1)
        self.answer(
            self.user,
            repeated,
            is_correct=False,
            confidence="high",
            answered_at=self.now - timedelta(days=3),
        )
        self.answer(
            self.user,
            repeated,
            is_correct=True,
            confidence="high",
            answered_at=self.now,
        )
        for number in (2, 3):
            question = self.make_question(skill, number)
            self.answer(
                self.user,
                question,
                is_correct=True,
                confidence="high",
                answered_at=self.now - timedelta(days=number),
            )

        self.assertAlmostEqual(calculate_skill_weakness(self.user, skill), 0.0)

    def test_weakness_uses_at_most_ten_latest_unique_answers(self):
        skill = self.make_skill("история", order=1)
        for number in range(12):
            question = self.make_question(skill, number)
            is_recent = number >= 2
            self.answer(
                self.user,
                question,
                is_correct=is_recent,
                confidence="high",
                answered_at=self.now - timedelta(days=12 - number),
            )

        self.assertAlmostEqual(calculate_skill_weakness(self.user, skill), 0.0)

    def test_another_users_answers_do_not_change_the_score(self):
        skill = self.make_skill("изоляция", order=1)
        questions = [self.make_question(skill, number) for number in range(3)]
        other = User.objects.create_user(username="other", password="StrongPass123")
        for number, question in enumerate(questions):
            self.answer(
                self.user,
                question,
                is_correct=True,
                confidence="high",
                answered_at=self.now - timedelta(days=2, minutes=number),
            )
            self.answer(
                other,
                question,
                is_correct=False,
                confidence="high",
                answered_at=self.now - timedelta(minutes=number),
            )

        self.assertAlmostEqual(calculate_skill_weakness(self.user, skill), 0.0)
        self.assertAlmostEqual(calculate_skill_weakness(other, skill), 1.0)

    def test_new_user_receives_five_unique_questions(self):
        skill = self.make_skill("старт", order=1)
        for number in range(6):
            self.make_question(skill, number)

        questions = select_adaptive_questions(self.user, self.topic)

        self.assertEqual(len(questions), 5)
        self.assertEqual(len({question.pk for question in questions}), 5)
        self.assertTrue(all(question.difficulty == 1 for question in questions))
        self.assertTrue(all(question.skill.topic_id == self.topic.pk for question in questions))

    def test_cold_start_prefers_the_least_studied_skill_and_new_questions(self):
        studied = self.make_skill("уже отвечал", order=1)
        fresh = self.make_skill("ещё не изучен", order=2)
        answered = []
        for number in range(2):
            question = self.make_question(studied, number)
            answered.append(question)
            self.answer(
                self.user,
                question,
                is_correct=True,
                confidence="low",
                answered_at=self.now - timedelta(days=number + 1),
            )
        new_studied = [self.make_question(studied, number) for number in range(2, 5)]
        new_fresh = [self.make_question(fresh, number) for number in range(3)]

        questions = select_adaptive_questions(self.user, self.topic)
        selected_ids = {question.pk for question in questions}

        self.assertEqual(len(questions), 5)
        self.assertEqual(len(selected_ids), 5)
        self.assertTrue(all(question.pk in selected_ids for question in new_fresh))
        self.assertTrue(selected_ids.isdisjoint(question.pk for question in answered))
        self.assertTrue(selected_ids.issubset(question.pk for question in [*new_studied, *new_fresh]))

    def test_fallback_reuses_answered_questions_without_repeating_inside_the_quiz(self):
        fresh = self.make_skill("новый", order=1)
        studied = self.make_skill("старый", order=2)
        new_questions = [
            self.make_question(fresh, 1),
            self.make_question(studied, 1),
        ]
        answered = []
        for number in range(3):
            question = self.make_question(studied, number + 2)
            answered.append(question)
            self.answer(
                self.user,
                question,
                is_correct=False,
                confidence="low",
                answered_at=self.now - timedelta(days=number + 1),
            )

        questions = select_adaptive_questions(self.user, self.topic)
        selected_ids = [question.pk for question in questions]

        self.assertEqual(len(selected_ids), 5)
        self.assertEqual(len(set(selected_ids)), 5)
        self.assertTrue(all(question.pk in selected_ids for question in new_questions))
        self.assertEqual(len(set(selected_ids) & {question.pk for question in answered}), 3)

    def test_high_weakness_skill_is_preferred(self):
        weak = self.make_skill("слабый", order=1)
        strong = self.make_skill("сильный", order=2)
        weak_questions = []
        for number in range(3):
            question = self.make_question(weak, number)
            weak_questions.append(question)
            self.answer(
                self.user,
                question,
                is_correct=False,
                confidence="high",
                answered_at=self.now - timedelta(days=number + 1),
            )
        for number in range(3):
            question = self.make_question(strong, number)
            self.answer(
                self.user,
                question,
                is_correct=True,
                confidence="high",
                answered_at=self.now - timedelta(days=number + 1),
            )

        questions = select_adaptive_questions(self.user, self.topic)
        weak_ids = {question.pk for question in weak_questions}

        self.assertEqual(len(questions), 5)
        self.assertEqual(len({question.pk for question in questions}), 5)
        self.assertEqual(weak_ids, {question.pk for question in questions} & weak_ids)

    def test_start_quiz_creates_attempt_with_five_unique_questions(self):
        skill = self.make_skill("тест", order=1)
        for number in range(5):
            self.make_question(skill, number)
        self.client.force_login(self.user)

        response = self.client.post(reverse("learning:start_quiz", args=[self.topic.pk]))

        attempt = QuizAttempt.objects.get()
        assigned = list(attempt.assigned_questions.order_by("order"))
        self.assertRedirects(response, reverse("learning:quiz_detail", args=[attempt.pk]))
        self.assertEqual(attempt.user, self.user)
        self.assertEqual(attempt.topic, self.topic)
        self.assertEqual(len(assigned), 5)
        self.assertEqual([item.order for item in assigned], [1, 2, 3, 4, 5])
        self.assertEqual(len({item.question_id for item in assigned}), 5)

    def test_start_quiz_does_not_create_attempt_when_fewer_than_five_questions(self):
        skill = self.make_skill("мало вопросов", order=1)
        for number in range(4):
            self.make_question(skill, number)
        self.make_question(skill, 5, difficulty=2)
        self.client.force_login(self.user)

        response = self.client.post(reverse("learning:start_quiz", args=[self.topic.pk]))

        self.assertContains(response, "Недостаточно вопросов в теме")
        self.assertEqual(QuizAttempt.objects.count(), 0)
        self.assertEqual(AttemptQuestion.objects.count(), 0)

    def test_first_quiz_spreads_across_different_skills(self):
        skills = [self.make_skill(f"навык {number}", order=number) for number in range(1, 7)]
        for skill in skills:
            self.make_question(skill, 1)
            self.make_question(skill, 2)

        excluded_skills = []
        for _ in range(40):
            questions = select_adaptive_questions(self.user, self.topic)
            skill_ids = [question.skill_id for question in questions]
            self.assertEqual(len(questions), 5)
            self.assertEqual(len(set(skill_ids)), 5)
            self.assertEqual(len({question.pk for question in questions}), 5)
            excluded_skills.append(frozenset(skill.pk for skill in skills) - set(skill_ids))

        self.assertGreater(len(set(excluded_skills)), 1)

    def test_mastered_skill_does_not_keep_three_questions(self):
        mastered = self.make_skill("освоенный", order=1)
        for number in range(3):
            question = self.make_question(mastered, number)
            self.answer(
                self.user,
                question,
                is_correct=True,
                confidence="high",
                answered_at=self.now - timedelta(days=number + 1),
            )
        for number in range(3, 6):
            self.make_question(mastered, number)
        for number in range(2, 6):
            skill = self.make_skill(f"новый {number}", order=number)
            self.make_question(skill, 1)

        questions = select_adaptive_questions(self.user, self.topic)
        mastered_questions = [question for question in questions if question.skill_id == mastered.pk]

        self.assertEqual(len(questions), 5)
        self.assertEqual(len({question.pk for question in questions}), 5)
        self.assertEqual(len(mastered_questions), 1)
        self.assertEqual(len({question.skill_id for question in questions}), 5)
        self.assertAlmostEqual(calculate_skill_weakness(self.user, mastered), 0.0)

    def test_weak_skill_receives_exploitation_share_from_new_questions(self):
        weak = self.make_skill("слабый", order=1)
        answered = []
        for number in range(3):
            question = self.make_question(weak, number)
            answered.append(question)
            self.answer(
                self.user,
                question,
                is_correct=False,
                confidence="high",
                answered_at=self.now - timedelta(days=number + 1),
            )
        new_weak = [self.make_question(weak, number) for number in range(3, 6)]
        for number in range(2, 6):
            skill = self.make_skill(f"другой {number}", order=number)
            self.make_question(skill, 1)
            self.make_question(skill, 2)

        questions = select_adaptive_questions(self.user, self.topic)
        weak_ids = {question.pk for question in questions if question.skill_id == weak.pk}
        other_ids = [question.skill_id for question in questions if question.skill_id != weak.pk]

        self.assertEqual(len(questions), 5)
        self.assertEqual(len({question.pk for question in questions}), 5)
        self.assertEqual(weak_ids, {question.pk for question in new_weak})
        self.assertTrue(weak_ids.isdisjoint(question.pk for question in answered))
        self.assertEqual(len(other_ids), 2)
        self.assertEqual(len(set(other_ids)), 2)

    def test_answered_questions_wait_until_new_ones_run_out(self):
        skill = self.make_skill("без повторов", order=1)
        answered = []
        for number in range(2):
            question = self.make_question(skill, number)
            answered.append(question)
            self.answer(
                self.user,
                question,
                is_correct=True,
                confidence="medium",
                answered_at=self.now - timedelta(days=number + 1),
            )
        fresh = [self.make_question(skill, number) for number in range(2, 8)]
        incomplete = QuizAttempt.objects.create(
            user=self.user,
            topic=self.topic,
            is_completed=False,
        )
        StudentAnswer.objects.create(
            answer=fresh[0].options.get(),
            quiz_attempt=incomplete,
            question=fresh[0],
            confidence="low",
            is_correct=False,
        )

        questions = select_adaptive_questions(self.user, self.topic)
        selected_ids = {question.pk for question in questions}

        self.assertEqual(len(questions), 5)
        self.assertEqual(len(selected_ids), 5)
        self.assertTrue(selected_ids.isdisjoint(question.pk for question in answered))
        self.assertTrue(selected_ids.issubset(question.pk for question in fresh))

    def test_training_uses_other_new_questions_before_weak_skill_repeats(self):
        weak = self.make_skill("слабый", order=1)
        answered = []
        for number in range(3):
            question = self.make_question(weak, number)
            answered.append(question)
            self.answer(
                self.user,
                question,
                is_correct=False,
                confidence="high",
                answered_at=self.now - timedelta(days=number + 1),
            )
        fresh = []
        for number in range(5):
            skill = self.make_skill(f"новый {number}", order=number + 2)
            fresh.append(self.make_question(skill, 1))

        questions = select_adaptive_questions(self.user, self.topic)
        selected_ids = {question.pk for question in questions}

        self.assertGreater(calculate_skill_weakness(self.user, weak), 0.2)
        self.assertEqual(len(questions), 5)
        self.assertEqual(len(selected_ids), 5)
        self.assertTrue(selected_ids.isdisjoint(question.pk for question in answered))
        self.assertEqual(selected_ids, {question.pk for question in fresh})

    def test_training_repeats_only_when_the_topic_lacks_new_questions(self):
        weak = self.make_skill("слабый", order=1)
        answered = []
        for number in range(4):
            question = self.make_question(weak, number)
            answered.append(question)
            self.answer(
                self.user,
                question,
                is_correct=False,
                confidence="high",
                answered_at=self.now - timedelta(days=number + 1),
            )
        fresh = [
            self.make_question(self.make_skill("новый 1", order=2), 1),
            self.make_question(self.make_skill("новый 2", order=3), 1),
        ]

        questions = select_adaptive_questions(self.user, self.topic)
        selected_ids = [question.pk for question in questions]
        answered_ids = {question.pk for question in answered}

        self.assertEqual(len(selected_ids), 5)
        self.assertEqual(len(set(selected_ids)), 5)
        self.assertTrue(all(question.pk in selected_ids for question in fresh))
        self.assertEqual(len(set(selected_ids) & answered_ids), 3)

    def test_first_quiz_with_nine_skills_uses_five_different_skills(self):
        skills = [self.make_skill(f"навык {number}", order=number) for number in range(1, 10)]
        for skill in skills:
            self.make_question(skill, 1)

        questions = select_adaptive_questions(self.user, self.topic)

        self.assertEqual(len(questions), 5)
        self.assertEqual(len({question.pk for question in questions}), 5)
        self.assertEqual(len({question.skill_id for question in questions}), 5)

    def test_three_skills_fill_five_questions_without_duplicates(self):
        skills = [self.make_skill(f"навык {number}", order=number) for number in range(1, 4)]
        for skill in skills:
            for number in range(4):
                self.make_question(skill, number)

        questions = select_adaptive_questions(self.user, self.topic)
        counts = {}
        for question in questions:
            counts[question.skill_id] = counts.get(question.skill_id, 0) + 1

        self.assertEqual(len(questions), 5)
        self.assertEqual(len({question.pk for question in questions}), 5)
        self.assertEqual(set(counts), {skill.pk for skill in skills})
        self.assertTrue(all(amount <= 2 for amount in counts.values()))

    def test_incomplete_attempt_does_not_change_weakness(self):
        skill = self.make_skill("черновик", order=1)
        questions = [self.make_question(skill, number) for number in range(3)]
        attempt = QuizAttempt.objects.create(
            user=self.user,
            topic=self.topic,
            is_completed=False,
        )
        for question in questions:
            StudentAnswer.objects.create(
                answer=question.options.get(),
                quiz_attempt=attempt,
                question=question,
                confidence="high",
                is_correct=False,
            )

        self.assertIsNone(calculate_skill_weakness(self.user, skill))
        selected = select_adaptive_questions(self.user, self.topic)
        self.assertTrue({question.pk for question in questions}.issuperset(
            question.pk for question in selected
        ))
