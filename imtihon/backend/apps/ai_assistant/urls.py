from django.urls import path

from . import views

urlpatterns = [
    path("status/", views.StatusView.as_view(), name="ai-status"),
    path("generate/", views.GenerateView.as_view(), name="ai-generate"),
    path("suggest/", views.SuggestView.as_view(), name="ai-suggest"),
    path("review/", views.ReviewView.as_view(), name="ai-review"),
]
