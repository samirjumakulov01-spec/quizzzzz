from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("users", views.AdminUserViewSet, basename="admin-user")
router.register("quizzes", views.AdminQuizViewSet, basename="admin-quiz")
router.register("activity-logs", views.ActivityLogViewSet, basename="admin-activity")

urlpatterns = [
    path("settings/", views.PlatformSettingsView.as_view(), name="admin-settings"),
    path("reports/", views.ReportsView.as_view(), name="admin-reports"),
] + router.urls
