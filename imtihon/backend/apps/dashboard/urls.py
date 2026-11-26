from django.urls import path

from . import views

urlpatterns = [
    path("student/", views.StudentDashboardView.as_view(), name="dashboard-student"),
    path("creator/", views.CreatorDashboardView.as_view(), name="dashboard-creator"),
    path("admin/", views.AdminDashboardView.as_view(), name="dashboard-admin"),
]
