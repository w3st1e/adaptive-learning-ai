from learning.models import StudentAnswer, Skill, Topic, Question

COEFFICIENT = 0.2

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

    all_weaknesses.sort(key=lambda pair: -pair[1])

    return all_weaknesses

def get_unexplored_skill(user, topic, count=5):
    skills = Skill.objects.filter(
        topic=topic
    )
    insufficient_skills = [skill for skill in skills if calculate_skill_weakness(user, skill) is None]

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

    all_unique_answered_questions_for_skill.sort(key=lambda pair: pair[1])
    return all_unique_answered_questions_for_skill


def select_adaptive_questions(user, topic, count=5):
    weak_skills = get_weak_skills(user, topic)

    if not weak_skills:
        all_unique_answered_questions_for_skill = get_skill_answer_counts(user=user, topic=topic)
        
        answered_ids = StudentAnswer.objects.filter(
            quiz_attempt__user=user,
            quiz_attempt__is_completed=True
        ).values_list('question_id', flat=True)

        if not all_unique_answered_questions_for_skill:
            return []
        least_explored_skill = all_unique_answered_questions_for_skill[0][0]

        least_explored_skill_questions = list(Question.objects.filter(
            skill=least_explored_skill,
            difficulty=1
        ).order_by('?').exclude(pk__in=answered_ids)[:min(3, count)])

        selected_ids = [
            question.pk for question in least_explored_skill_questions
        ]

        left_questions = Question.objects.filter(
            skill__topic=topic,
            difficulty=1,
        ).order_by('?').exclude(pk__in=selected_ids).exclude(pk__in=answered_ids)[:count - len(least_explored_skill_questions)]


        questions = list(least_explored_skill_questions) + list(left_questions)

        if len(questions) < count:
            left_questions_count = count - len(questions)

            selected_ids = [
                question.pk for question in questions
            ]

            additional_questions = list(Question.objects.filter(
                difficulty=1,
                skill__topic=topic
            ).order_by('?').exclude(pk__in=selected_ids)[:left_questions_count])

            questions.extend(additional_questions)

        return questions
    exploitation_count = round(count * 0.6)
    weakest_skill = weak_skills[0][0]

    exploitation_questions = list(Question.objects.filter(
        skill=weakest_skill,
        difficulty=1
    ).order_by('?')[:exploitation_count])

    selected_ids = [
        question.pk for question in exploitation_questions
    ]


    exploration_count = count - exploitation_count
    exploration_questions = list(Question.objects.filter(skill__topic=topic, difficulty=1).exclude(pk__in=selected_ids).order_by('?')[:exploration_count])

    resulting_questions = list(exploitation_questions) + list(exploration_questions)

    if len(resulting_questions) < count:
        missing_count = count - len(resulting_questions)

        resulting_questions_ids = [question.pk for question in resulting_questions]

        additional_questions = Question.objects.filter(skill__topic=topic, difficulty=1).exclude(pk__in=resulting_questions_ids).order_by('?')[:missing_count]

        resulting_questions.extend(additional_questions)
        

   
    return resulting_questions

