from django.urls import path
from . import views

app_name = "learning"

urlpatterns = [
    path("start/", views.study, name="start"),
    path("topics/<int:topic_id>/skills/", views.topic_skills, name="topic_skills"),
    path("results/", views.results, name="results"),

    path(
        "quiz/start/<int:topic_id>/",
        views.start_quiz,
        name="start_quiz"
    ),
    path(
        "quiz/<int:attempt_id>/",
        views.quiz_detail,
        name="quiz_detail"
    ),
    path(
        "quiz/<int:attempt_id>/submit/",
        views.submit_quiz,
        name="submit_quiz",
    ),
    path(
        "quiz/<int:attempt_id>/results/",
        views.quiz_results,
        name="quiz_results",
    ),
    path(
        "quiz/<int:attempt_id>/answers/<int:answer_id>/explain/",
        views.explain_mistake,
        name="explain_mistake",
    ),
]