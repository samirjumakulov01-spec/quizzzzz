from django.shortcuts import get_object_or_404
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import IsCreator, is_admin
from apps.quizzes.models import Quiz

from . import services
from .models import Achievement, QuizResult, UserAchievement


class QuizResultSerializer(serializers.ModelSerializer):
    quiz_title = serializers.CharField(source="quiz.title", read_only=True)
    username = serializers.CharField(source="user.username", read_only=True)
    email = serializers.SerializerMethodField()
    mode = serializers.CharField(source="attempt.mode", read_only=True)

    class Meta:
        model = QuizResult
        fields = [
            "id", "attempt", "quiz", "quiz_title", "user", "username", "email", "mode", "score", "max_score",
            "percentage", "correct_count", "incorrect_count", "unanswered_count", "total_questions",
            "time_spent_seconds", "passed", "created_at",
        ]

    def get_email(self, obj):
        # e-mail only for the quiz owner / admin views
        return obj.user.email if self.context.get("show_email") else None


class ResultViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """The caller's own results."""

    serializer_class = QuizResultSerializer
    filterset_fields = ["quiz", "passed", "attempt"]
    ordering_fields = ["created_at", "percentage", "score"]

    def get_queryset(self):
        return QuizResult.objects.filter(user=self.request.user).select_related("quiz", "user", "attempt")

    @action(detail=False, methods=["get"])
    def summary(self, request):
        return Response(services.user_summary(request.user))

    @action(detail=False, methods=["get"])
    def progress(self, request):
        return Response({"series": services.user_progress(request.user), **services.answer_breakdown(request.user)})


class QuizStatsView(APIView):
    """Creator analytics: aggregate + per-question statistics + participant results."""

    permission_classes = [IsCreator]

    def get(self, request, quiz_id):
        qs = Quiz.objects.all() if is_admin(request.user) else Quiz.objects.filter(owner=request.user)
        quiz = get_object_or_404(qs, pk=quiz_id)
        results = QuizResult.objects.filter(quiz=quiz).select_related("user", "quiz", "attempt").order_by("-created_at")[:500]
        return Response({
            **services.quiz_statistics(quiz),
            "participants_results": QuizResultSerializer(results, many=True, context={"show_email": True}).data,
        })


class LeaderboardView(APIView):
    def get(self, request, quiz_id):
        quiz = get_object_or_404(Quiz.objects.visible_to(request.user), pk=quiz_id)
        best = {}
        for r in QuizResult.objects.filter(quiz=quiz).select_related("user").order_by("-percentage", "time_spent_seconds"):
            if r.user_id not in best:
                best[r.user_id] = {"username": r.user.username, "percentage": float(r.percentage), "score": r.score,
                                   "time_spent_seconds": r.time_spent_seconds}
            if len(best) >= 20:
                break
        return Response(list(best.values()))


class AchievementView(APIView):
    def get(self, request):
        services.ensure_default_achievements()
        earned = {ua.achievement_id: ua.created_at for ua in UserAchievement.objects.filter(user=request.user)}
        return Response([
            {"code": a.code, "name": a.name, "description": a.description, "icon": a.icon,
             "earned": a.id in earned, "earned_at": earned.get(a.id)}
            for a in Achievement.objects.filter(is_active=True)
        ])
