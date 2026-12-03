from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F, OuterRef, Q, Subquery
from django.views.decorators.http import require_POST
from django.shortcuts import render, get_object_or_404, redirect
from django.urls import NoReverseMatch, reverse
from django.utils import timezone
from django.http import HttpResponse, JsonResponse
from .models import Subject, Topic, QuizAttempt, Question, AttemptQuestion, AnswerOption, StudentAnswer
from .services.adaptation import calculate_skill_weakness, select_adaptive_questions
from .services.llm import (
    REQUEST_TIMEOUT_SECONDS,
    ExplanationUnavailable,
    api_configured,
    explain_mistake as request_explanation,
)

INCOMPLETE_QUIZ_MESSAGE = "Ответьте на все вопросы перед завершением теста"


@login_required
def study(request):
    subjects = Subject.objects.prefetch_related("topics__skills").order_by("name")
    has_topics = Topic.objects.exists()
    open_attempts = {}
    unfinished = QuizAttempt.objects.filter(
        user=request.user,
        is_completed=False,
    ).order_by("-started_at")
    for attempt in unfinished:
        open_attempts.setdefault(attempt.topic_id, attempt)
    progress = {}
    for subject in subjects:
        for topic in subject.topics.all():
            progress[topic.pk] = _topic_progress(request.user, topic)
    return render(
        request,
        "learning/study.html",
        {
            "subjects": subjects,
            "has_topics": has_topics,
            "open_attempts": open_attempts,
            "progress": progress,
        },
    )


@login_required
def topic_skills(request, topic_id):
    topic = get_object_or_404(
        Topic.objects.select_related("subject").prefetch_related("skills"),
        pk=topic_id,
    )
    return render(
        request,
        "learning/topic_skills.html",
        {
            "topic": topic,
            "rows": _skill_rows(request.user, topic),
        },
    )


@login_required
def results(request):
    attempts = (
        QuizAttempt.objects.filter(user=request.user, is_completed=True)
        .select_related("topic", "topic__subject")
        .annotate(
            correct_count=Count("answers", filter=Q(answers__is_correct=True)),
            total_count=Count("answers"),
        )
        .order_by(F("completed_at").desc(nulls_last=True), "-pk")
    )
    page = Paginator(attempts, 10).get_page(request.GET.get("page"))
    numbers = _user_test_numbers(request.user.pk)
    for attempt in page.object_list:
        total = attempt.total_count or 0
        attempt.percent = round(100 * attempt.correct_count / total) if total else 0
        attempt.test_number = numbers.get(attempt.pk)
    return render(request, "learning/results.html", {"page_obj": page})

@login_required
@require_POST
def start_quiz(request, topic_id):
    topic = get_object_or_404(Topic, pk=topic_id)

    questions = list(select_adaptive_questions(request.user, topic))


    if len(questions) < 5:
        return_attempt = request.POST.get("return_attempt", "")
        if return_attempt.isdigit():
            finished = QuizAttempt.objects.filter(
                pk=int(return_attempt),
                user=request.user,
                topic=topic,
                is_completed=True,
            ).first()
            if finished is not None:
                results_url = reverse("learning:quiz_results", args=[finished.pk])
                return redirect(f"{results_url}?retry=short")
        return HttpResponse('Недостаточно вопросов в теме')
    else:
        with transaction.atomic():
            new_quiz = QuizAttempt.objects.create(
                user=request.user,
                topic=topic,
                mode='confidence'
            )
            for order, question in enumerate(questions, start=1):
                AttemptQuestion.objects.create(
                    attempt=new_quiz,
                    question=question,
                    order=order
                )

            return redirect('learning:quiz_detail', attempt_id=new_quiz.pk)

@login_required
def quiz_detail(request, attempt_id):
    attempt = get_object_or_404(
        QuizAttempt.objects.select_related("topic", "topic__subject"),
        pk=attempt_id,
        user=request.user
    )
    return _render_quiz(request, attempt)


def _render_quiz(request, attempt, form_errors=None, question_errors=None):
    assigned = (
        attempt.assigned_questions
        .select_related("question", "question__skill")
        .prefetch_related("question__options")
        .order_by("order")
    )
    try:
        submit_url = reverse("learning:submit_quiz", args=[attempt.pk])
    except NoReverseMatch:
        submit_url = ""

    return render(
        request,
        "learning/quiz_detail.html",
        {
            "attempt": attempt,
            "assigned": assigned,
            "submit_url": submit_url,
            "form_errors": form_errors or [],
            "question_errors": question_errors or {},
        },
    )

@login_required
@require_POST
def submit_quiz(request, attempt_id):
    attempt = get_object_or_404(
        QuizAttempt.objects.select_related("topic", "topic__subject"),
        user=request.user,
        pk=attempt_id
    )

    if attempt.is_completed:
        return HttpResponse('Тест уже завершен', status=409)

    assigned_questions = attempt.assigned_questions.select_related('question').order_by('order')

    answers_data = []
    for question in assigned_questions:
        question_id = question.question_id
        answer = request.POST.get(f'answer_{question_id}')
        confidence = request.POST.get(f'confidence_{question_id}')
        answers_data.append(
            {
                'id': question_id,
                'answer': answer,
                'confidence': confidence
            }
        )

    # validation 
    validated_answers = []

    if len(answers_data) != 5:
        return HttpResponse('Invalid quiz', status=400)

    incomplete = {
        data["id"]: INCOMPLETE_QUIZ_MESSAGE
        for data in answers_data
        if not data["answer"] or not data["confidence"]
    }
    if incomplete:
        return _render_quiz(
            request,
            attempt,
            form_errors=[INCOMPLETE_QUIZ_MESSAGE],
            question_errors=incomplete,
        )

    for data in answers_data:
        if data['confidence'] not in ('low', 'medium', 'high'):
            return HttpResponse('Invalid data for "Confidence" option', status=400)

        # Answer belongs to right question
        try:
            answer_id = int(data['answer'])
        except (ValueError, TypeError):
            return HttpResponse('Invalid answer ID', status=400)

        if answer_id <= 0:
            return HttpResponse('Invalid answer ID', status=400)

        option = AnswerOption.objects.filter(
            pk=answer_id,
            question__id=data['id']
        ).first()

        if option is None:
            return HttpResponse('Invalid data', status=400)
        validated_answers.append(
            {
                'question_id': data['id'],
                'option': option,
                'confidence': data['confidence']
            }
        )
    with transaction.atomic():
        for data in validated_answers:
            StudentAnswer.objects.create(
                answer=data['option'],
                quiz_attempt=attempt,
                question_id=data['question_id'],
                confidence=data['confidence'],
                is_correct=data['option'].is_correct
            )
        attempt.is_completed = True
        attempt.completed_at = timezone.now()
        attempt.save()

    return redirect("learning:quiz_results", attempt_id=attempt.pk)


CONFIDENCE_LABELS = {
    "high": "Был уверен",
    "medium": "Сомневался",
    "low": "Выбирал наугад",
}

DATABASE_EXPLANATION_MISSING = "Для этого вопроса объяснение пока не подготовлено."
UNAVAILABLE_NOTICE = "Сервис пояснений сейчас недоступен. Показано объяснение из базы."
RATE_LIMIT_NOTICE = "Слишком много запросов подряд. Показано объяснение из базы."
BUSY_NOTICE = "Пояснение уже запрашивается. Показано объяснение из базы."
EXPLAIN_RATE_LIMIT = 8
EXPLAIN_RATE_WINDOW_SECONDS = 10 * 60
EXPLAIN_CACHE_SECONDS = 6 * 60 * 60
EXPLAIN_FAILURE_CACHE_SECONDS = 45


@login_required
def quiz_results(request, attempt_id):
    attempt = get_object_or_404(
        QuizAttempt.objects.select_related("topic", "topic__subject", "user"),
        pk=attempt_id,
        user=request.user,
    )
    if not attempt.is_completed:
        return redirect("learning:quiz_detail", attempt_id=attempt.pk)

    question_order = AttemptQuestion.objects.filter(
        attempt=attempt,
        question_id=OuterRef("question_id"),
    ).values("order")[:1]
    answers = list(
        StudentAnswer.objects.filter(quiz_attempt=attempt)
        .select_related("question", "question__skill", "answer")
        .annotate(question_order=Subquery(question_order))
        .order_by("question_order", "pk")
    )
    correct_options = {
        option.question_id: option
        for option in AnswerOption.objects.filter(
            question_id__in=[answer.question_id for answer in answers],
            is_correct=True,
        ).order_by("order", "pk")
    }
    rows = [
        {
            "order": answer.question_order,
            "question": answer.question,
            "selected": answer.answer,
            "correct": correct_options.get(answer.question_id),
            "answer_id": answer.pk,
            "is_correct": answer.is_correct,
            "confidence": CONFIDENCE_LABELS.get(answer.confidence, "Не указано"),
            "confidence_level": answer.confidence if answer.confidence in CONFIDENCE_LABELS else "unknown",
        }
        for answer in answers
    ]
    correct_count = sum(row["is_correct"] for row in rows)
    total_count = len(rows)
    percent = round(100 * correct_count / total_count) if total_count else 0
    skills = _skill_summaries(rows)
    numbers = _user_test_numbers(attempt.user_id)
    previous_result = _previous_result(attempt, numbers)
    if len(skills) > 1 and previous_result is not None:
        _attach_previous_skills(skills, previous_result["id"])
    return render(
        request,
        "learning/quiz_results.html",
        {
            "attempt": attempt,
            "test_number": numbers.get(attempt.pk),
            "rows": rows,
            "skills": skills if len(skills) > 1 else [],
            "previous_result": previous_result,
            "correct_count": correct_count,
            "total_count": total_count,
            "percent": percent,
            "explanation_fallback": DATABASE_EXPLANATION_MISSING,
            "history_page": _history_page(request),
            "retry_error": (
                "Недостаточно вопросов в теме"
                if request.GET.get("retry") == "short"
                else ""
            ),
        },
    )


def _history_page(request):
    raw = request.GET.get("page", "")
    if raw.isdigit() and int(raw) > 0:
        return int(raw)
    return None


def _skill_summaries(rows):
    summaries = []
    index = {}
    for row in rows:
        skill = row["question"].skill
        item = index.get(skill.pk)
        if item is None:
            item = {"id": skill.pk, "name": skill.name, "correct": 0, "total": 0, "previous": None}
            index[skill.pk] = item
            summaries.append(item)
        item["total"] += 1
        item["correct"] += int(bool(row["is_correct"]))
    return summaries


def _attach_previous_skills(summaries, previous_attempt_id):
    index = {item["id"]: item for item in summaries}
    prior = StudentAnswer.objects.filter(
        quiz_attempt_id=previous_attempt_id,
        question__skill_id__in=index,
    ).select_related("question")
    for answer in prior:
        item = index[answer.question.skill_id]
        bucket = item["previous"]
        if bucket is None:
            bucket = {"correct": 0, "total": 0}
            item["previous"] = bucket
        bucket["total"] += 1
        bucket["correct"] += int(answer.is_correct)


def _user_test_numbers(user_id):
    attempt_ids = (
        QuizAttempt.objects.filter(user_id=user_id, is_completed=True)
        .order_by(F("completed_at").asc(nulls_last=True), "pk")
        .values_list("pk", flat=True)
    )
    return {pk: number for number, pk in enumerate(attempt_ids, start=1)}


def _previous_result(attempt, numbers):
    if attempt.completed_at is None:
        return None
    previous = (
        QuizAttempt.objects.filter(
            user_id=attempt.user_id,
            topic_id=attempt.topic_id,
            is_completed=True,
            completed_at__lt=attempt.completed_at,
        )
        .annotate(
            correct_count=Count("answers", filter=Q(answers__is_correct=True)),
            answer_count=Count("answers"),
        )
        .order_by("-completed_at", "-pk")
        .first()
    )
    if previous is None or not previous.answer_count:
        return None
    return {
        "id": previous.pk,
        "number": numbers.get(previous.pk),
        "correct": previous.correct_count,
        "total": previous.answer_count,
        "percent": round(100 * previous.correct_count / previous.answer_count),
    }


def skill_status(score):
    if score is None:
        return "Недостаточно данных", "unknown"
    if score <= 0.2:
        return "Хорошо получается", "good"
    if score <= 0.5:
        return "Стоит закрепить", "review"
    return "Нужна практика", "practice"


def _skill_progress(user, topic):
    scored = []
    unknown = []
    for skill in topic.skills.all():
        score = calculate_skill_weakness(user, skill)
        status, level = skill_status(score)
        row = {
            "skill": skill,
            "status": status,
            "level": level,
            "meter": 0 if score is None else round(score * 100),
        }
        if score is None:
            unknown.append(row)
        else:
            row["score"] = score
            scored.append(row)
    scored.sort(key=lambda row: (-row["score"], row["skill"].order, row["skill"].name, row["skill"].pk))
    unknown.sort(key=lambda row: (row["skill"].order, row["skill"].name, row["skill"].pk))
    return scored + unknown


def _topic_progress(user, topic):
    rows = [row for row in _skill_progress(user, topic) if row["level"] != "unknown"]
    if not rows:
        return {"scored_count": 0, "focus_name": ""}
    return {"scored_count": len(rows), "focus_name": rows[0]["skill"].name}


def _skill_rows(user, topic):
    return _skill_progress(user, topic)


def _json(payload, status=200):
    return JsonResponse(payload, status=status, json_dumps_params={"ensure_ascii": False})


def _stored_explanation(answer):
    return answer.question.explanation.strip() or DATABASE_EXPLANATION_MISSING


def _database_payload(answer, notice, status=200):
    return _json(
        {
            "explanation": _stored_explanation(answer),
            "source": "database",
            "notice": notice,
        },
        status=status,
    )


def _model_payload(text):
    return _json({"explanation": text, "source": "model", "notice": ""})


def _explain_cache_key(answer_id):
    return f"explain-ok:plain:{answer_id}"


def _explain_failure_key(answer_id):
    return f"explain-fail:{answer_id}"


def _explain_lock_key(answer_id):
    return f"explain-lock:{answer_id}"


def _rate_limited(user_id):
    key = f"explain-rate:{user_id}"
    if cache.add(key, 1, EXPLAIN_RATE_WINDOW_SECONDS):
        return False
    try:
        count = cache.incr(key)
    except ValueError:
        cache.set(key, 1, EXPLAIN_RATE_WINDOW_SECONDS)
        return False
    return count > EXPLAIN_RATE_LIMIT


@login_required
@require_POST
def explain_mistake(request, attempt_id, answer_id):
    answer = get_object_or_404(
        StudentAnswer.objects.select_related("quiz_attempt", "question", "answer"),
        pk=answer_id,
        quiz_attempt_id=attempt_id,
        quiz_attempt__user=request.user,
    )
    if not answer.quiz_attempt.is_completed:
        return _json({"error": "Тест ещё не завершён"}, status=409)
    if answer.is_correct:
        return _json({"error": "Пояснение доступно только для неверного ответа"}, status=400)

    cached = cache.get(_explain_cache_key(answer.pk))
    if isinstance(cached, str) and cached:
        return _model_payload(cached)

    if not api_configured():
        return _database_payload(answer, UNAVAILABLE_NOTICE)

    if cache.get(_explain_failure_key(answer.pk)):
        return _database_payload(answer, UNAVAILABLE_NOTICE)

    if _rate_limited(request.user.pk):
        return _database_payload(answer, RATE_LIMIT_NOTICE, status=429)

    lock_timeout = int(REQUEST_TIMEOUT_SECONDS) + 5
    if not cache.add(_explain_lock_key(answer.pk), "1", lock_timeout):
        return _database_payload(answer, BUSY_NOTICE)

    try:
        cached = cache.get(_explain_cache_key(answer.pk))
        if isinstance(cached, str) and cached:
            return _model_payload(cached)
        correct = (
            AnswerOption.objects.filter(question_id=answer.question_id, is_correct=True)
            .order_by("order", "pk")
            .first()
        )
        try:
            text = request_explanation(
                question_text=answer.question.text,
                selected_text=answer.answer.text,
                correct_text=correct.text if correct else "Не указан",
                confidence=CONFIDENCE_LABELS.get(answer.confidence, "Не указано"),
                reference_explanation=answer.question.explanation,
            )
        except ExplanationUnavailable as exc:
            if exc.reason != "missing_key":
                cache.set(
                    _explain_failure_key(answer.pk),
                    "1",
                    EXPLAIN_FAILURE_CACHE_SECONDS,
                )
            return _database_payload(answer, UNAVAILABLE_NOTICE)
        cache.set(_explain_cache_key(answer.pk), text, EXPLAIN_CACHE_SECONDS)
        cache.delete(_explain_failure_key(answer.pk))
        return _model_payload(text)
    finally:
        cache.delete(_explain_lock_key(answer.pk))






        

