from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("banks", views.QuestionBankViewSet, basename="bank")
router.register("collections", views.QuestionCollectionViewSet, basename="collection")

urlpatterns = [
    path("import/preview/", views.ImportPreviewView.as_view(), name="import-preview"),
    path("import/commit/", views.ImportCommitView.as_view(), name="import-commit"),
    path("export/", views.ExportView.as_view(), name="question-export"),
] + router.urls
