import random

from learning.models import StudentAnswer, Skill, Topic, Question

COEFFICIENT = 0.2

# Experimental selection cutoff, separate from the Weakness Score formula.
# A scored skill at or below this value is treated as mastered and does not
# receive the exploitation block. The threshold has not been validated by research.
MASTERED_WEAKNESS_THRESHOLD = 0.2
EXPLOITATION_SHARE = 0.6

CONFIDENCE_VALUES = {
    'low': 0.0,
    'medium': 0.5,
    'high': 1.0
    }



def calculate_skill_weakness(user, skill):

    answers = StudentAnswer.objects.filter(
        quiz_attempt__user=user,
        question__skill=skill,
        quiz_attempt__is_completed=True
    ).order_by('-answered_at', '-pk')

    seen_questions = set()
    recent_answers = []

    for answer in answers:
        if len(recent_answers) == 10:
            break
        if(answer.question_id in seen_questions):
            continue
        else:
            seen_questions.add(answer.question_id)
            recent_answers.append(answer)

    if len(recent_answers) < 3:
        return None

    total_penalty = 0

    for recent_answer in recent_answers:
        is_right = recent_answer.is_correct
        confidence = CONFIDENCE_VALUES[recent_answer.confidence]

        current_penalty = (1 - COEFFICIENT) * (1 - is_right) + COEFFICIENT * abs(is_right - confidence)

        total_penalty += current_penalty

    total_penalty /= len(recent_answers)
    
    return total_penalty

def get_weak_skills(user, topic):
    skills = Skill.objects.filter(
        topic=topic
    )

    all_weaknesses = []

    for skill in skills:
        weakness = calculate_skill_weakness(user, skill)
        if weakness is not None:
            all_weaknesses.append((skill, weakness))

    return _shuffle_equal_groups(all_weaknesses, key=lambda pair: -pair[1])

def get_unexplored_skill(user, topic, count=5):
    skills = Skill.objects.filter(
        topic=topic
    )
    insufficient_skills = [skill for skill in skills if calculate_skill_weakness(user, skill) is None]
    random.shuffle(insufficient_skills)

    return insufficient_skills

def get_skill_answer_counts(user, topic):
    skills = Skill.objects.filter(topic=topic)

    all_unique_answered_questions_for_skill = []

    for skill in skills:
        unique_answered_questions = StudentAnswer.objects.filter(
            quiz_attempt__user=user,
            quiz_attempt__is_completed=True,
            question__skill=skill
        ).values('question_id').distinct().count()

        all_unique_answered_questions_for_skill.append((skill, unique_answered_questions))

    return _shuffle_equal_groups(
        all_unique_answered_questions_for_skill,
        key=lambda pair: pair[1],
    )


def _shuffle_equal_groups(items, key):
    """Sort by key and randomly order items that have the same key."""
    ordered = sorted(items, key=key)
    result = []
    bucket = []
    bucket_key = None
    for item in ordered:
        item_key = key(item)
        if bucket and item_key != bucket_key:
            random.shuffle(bucket)
            result.extend(bucket)
            bucket = []
        bucket.append(item)
        bucket_key = item_key
    if bucket:
        random.shuffle(bucket)
        result.extend(bucket)
    return result


def _skill_profiles(user, topic):
    skills = list(Skill.objects.filter(topic=topic))
    questions_by_skill = {}
    for question in Question.objects.filter(skill__topic=topic, difficulty=1):
        questions_by_skill.setdefault(question.skill_id, []).append(question)

    answered_ids = set()
    unique_counts = {}
    answered_rows = StudentAnswer.objects.filter(
        quiz_attempt__user=user,
        quiz_attempt__is_completed=True,
        question__skill__topic=topic,
    ).values_list("question_id", "question__skill_id")
    for question_id, skill_id in answered_rows:
        if question_id in answered_ids:
            continue
        answered_ids.add(question_id)
        unique_counts[skill_id] = unique_counts.get(skill_id, 0) + 1

    profiles = []
    for skill in skills:
        skill_questions = questions_by_skill.get(skill.pk, [])
        profiles.append({
            "skill": skill,
            "weakness": calculate_skill_weakness(user, skill),
            "unique_count": unique_counts.get(skill.pk, 0),
            "new": [question for question in skill_questions if question.pk not in answered_ids],
            "seen": [question for question in skill_questions if question.pk in answered_ids],
        })
    return profiles


def _question_pool(profile, selected_ids, repeats):
    source = profile["seen"] if repeats else profile["new"]
    pool = [question for question in source if question.pk not in selected_ids]
    random.shuffle(pool)
    return pool


def _take_from_skill(profile, target_count, selected, selected_ids, repeats):
    for question in _question_pool(profile, selected_ids, repeats):
        if len(selected) >= target_count:
            return
        selected.append(question)
        selected_ids.add(question.pk)


def _take_round_robin(profiles, target_count, selected, selected_ids, repeats):
    pools = []
    for profile in profiles:
        pool = _question_pool(profile, selected_ids, repeats)
        if pool:
            pools.append(pool)
    while len(selected) < target_count and pools:
        remaining = []
        for pool in pools:
            if len(selected) >= target_count:
                break
            question = pool.pop()
            if question.pk in selected_ids:
                if pool:
                    remaining.append(pool)
                continue
            selected.append(question)
            selected_ids.add(question.pk)
            if pool:
                remaining.append(pool)
        pools = remaining


def _fill_by_least_answered(profiles, selected, selected_ids, count, skip_skill_ids=()):
    others = [
        profile for profile in profiles
        if profile["skill"].pk not in skip_skill_ids
    ]
    ordered = _shuffle_equal_groups(others, key=lambda profile: profile["unique_count"])
    _take_round_robin(ordered, count, selected, selected_ids, repeats=False)
    _take_round_robin(ordered, count, selected, selected_ids, repeats=True)
    if len(selected) >= count:
        return
    everyone = _shuffle_equal_groups(profiles, key=lambda profile: profile["unique_count"])
    _take_round_robin(everyone, count, selected, selected_ids, repeats=False)
    _take_round_robin(everyone, count, selected, selected_ids, repeats=True)


def _select_spread(profiles, count):
    """Diagnosis and review: one pass across skills before anyone gets a second question."""
    selected = []
    _fill_by_least_answered(profiles, selected, set(), count)
    return selected


def _select_training(profiles, count):
    """Take new weak-skill questions up to about 60%, then other new questions.

    Repeats are used only after every suitable new question in the topic is
    already in the quiz. Avoiding a repeat is more important than keeping the
    60/40 split.
    """
    weak_profiles = [
        profile for profile in profiles
        if profile["weakness"] is not None and profile["weakness"] > MASTERED_WEAKNESS_THRESHOLD
    ]
    weak_profiles = _shuffle_equal_groups(weak_profiles, key=lambda profile: -profile["weakness"])
    weak_ids = {profile["skill"].pk for profile in weak_profiles}
    selected = []
    selected_ids = set()
    exploitation_count = round(count * EXPLOITATION_SHARE)

    for profile in weak_profiles:
        if len(selected) >= exploitation_count:
            break
        _take_from_skill(profile, exploitation_count, selected, selected_ids, repeats=False)

    others = [
        profile for profile in profiles
        if profile["skill"].pk not in weak_ids
    ]
    others = _shuffle_equal_groups(others, key=lambda profile: profile["unique_count"])
    _take_round_robin(others, count, selected, selected_ids, repeats=False)
    _take_round_robin(weak_profiles, count, selected, selected_ids, repeats=False)
    if len(selected) >= count:
        return selected

    weak_taken = sum(question.skill_id in weak_ids for question in selected)
    for profile in weak_profiles:
        if len(selected) >= count or weak_taken >= exploitation_count:
            break
        before = len(selected)
        room = min(count, len(selected) + exploitation_count - weak_taken)
        _take_from_skill(profile, room, selected, selected_ids, repeats=True)
        weak_taken += len(selected) - before

    ordered = _shuffle_equal_groups(profiles, key=lambda profile: profile["unique_count"])
    _take_round_robin(ordered, count, selected, selected_ids, repeats=True)
    return selected


def select_adaptive_questions(user, topic, count=5):
    profiles = _skill_profiles(user, topic)
    if not profiles:
        return []
    has_weak_skill = any(
        profile["weakness"] is not None and profile["weakness"] > MASTERED_WEAKNESS_THRESHOLD
        for profile in profiles
    )
    if has_weak_skill:
        return _select_training(profiles, count)
    return _select_spread(profiles, count)

