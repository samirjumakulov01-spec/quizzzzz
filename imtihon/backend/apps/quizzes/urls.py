from rest_framework.routers import DefaultRouter

from .views import CategoryViewSet, MyAssignmentsViewSet, QuizViewSet

router = DefaultRouter()
router.register("categories", CategoryViewSet, basename="category")
router.register("quizzes", QuizViewSet, basename="quiz")
router.register("my-assignments", MyAssignmentsViewSet, basename="my-assignment")

urlpatterns = router.urls
