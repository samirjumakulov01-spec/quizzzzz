from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from apps.core.views import health

api_patterns = [
    path("health/", health, name="health"),
    path("auth/", include("apps.accounts.urls")),
    path("", include("apps.quizzes.urls")),
    path("", include("apps.rounds.urls")),
    path("", include("apps.questions.urls")),
    path("question-bank/", include("apps.question_bank.urls")),
    path("attempts/", include("apps.attempts.urls")),
    path("results/", include("apps.results.urls")),
    path("multiplayer/", include("apps.multiplayer.urls")),
    path("ai/", include("apps.ai_assistant.urls")),
    path("notifications/", include("apps.notifications.urls")),
    path("dashboard/", include("apps.dashboard.urls")),
    path("admin/", include("apps.administration.urls")),
]

urlpatterns = [
    path(settings.ADMIN_URL, admin.site.urls),
    path("api/", include(api_patterns)),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
