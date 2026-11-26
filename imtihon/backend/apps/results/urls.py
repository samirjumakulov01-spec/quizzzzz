from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("", views.ResultViewSet, basename="result")

urlpatterns = [
    path("achievements/", views.AchievementView.as_view(), name="achievements"),
    path("quiz/<int:quiz_id>/stats/", views.QuizStatsView.as_view(), name="quiz-stats"),
    path("quiz/<int:quiz_id>/leaderboard/", views.LeaderboardView.as_view(), name="quiz-leaderboard"),
] + router.urls
