from django.db import transaction
from django.db.models import Count, Max
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.permissions import IsCreator
from apps.quizzes.models import Quiz

from .models import QuizRound
from .serializers import QuizRoundSerializer


class QuizRoundViewSet(viewsets.ModelViewSet):
    """Rounds of quizzes the caller owns. Filter with ``?quiz=<id>``."""

    serializer_class = QuizRoundSerializer
    permission_classes = [IsCreator]
    pagination_class = None
    filterset_fields = ["quiz"]

    def get_queryset(self):
        user = self.request.user
        qs = QuizRound.objects.all() if user.is_admin_role else QuizRound.objects.filter(quiz__owner=user)
        return qs.annotate(question_count=Count("quiz_questions")).order_by("order", "id")

    def perform_create(self, serializer):
        quiz = serializer.validated_data["quiz"]
        if "order" not in serializer.validated_data:
            nxt = (quiz.rounds.aggregate(m=Max("order"))["m"] or 0) + 1
            serializer.save(order=nxt)
        else:
            serializer.save()

    @action(detail=False, methods=["post"])
    def reorder(self, request):
        ids = request.data.get("ids") or []
        quiz_id = request.data.get("quiz")
        quizzes = Quiz.objects.all() if request.user.is_admin_role else Quiz.objects.filter(owner=request.user)
        quiz = quizzes.filter(pk=quiz_id).first()
        if quiz is None:
            return Response({"detail": "Quiz not found."}, status=404)
        with transaction.atomic():
            rounds = {r.id: r for r in quiz.rounds.select_for_update()}
            if set(ids) - set(rounds):
                return Response({"detail": "Unknown round id."}, status=400)
            for position, rid in enumerate(ids, start=1):
                rounds[rid].order = position
            QuizRound.objects.bulk_update([rounds[i] for i in ids], ["order"])
        return Response({"ok": True})
