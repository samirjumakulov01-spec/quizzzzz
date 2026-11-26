from rest_framework.routers import DefaultRouter

from .views import QuizRoundViewSet

router = DefaultRouter()
router.register("rounds", QuizRoundViewSet, basename="round")

urlpatterns = router.urls
