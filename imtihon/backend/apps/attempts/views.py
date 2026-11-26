from django.shortcuts import get_object_or_404
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.administration.services import log_activity

from . import services
from .models import AttemptMode, QuizAttempt
from .serializers import (
    AnswerSerializer,
    QuizAttemptSerializer,
    ReviewItemSerializer,
    StartAttemptSerializer,
    serialize_live_question,
)


class AttemptViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Solo attempts. Users only ever see their own attempts."""

    serializer_class = QuizAttemptSerializer
    filterset_fields = ["quiz", "status", "mode"]

    def get_queryset(self):
        return QuizAttempt.objects.filter(user=self.request.user).select_related("quiz", "result")

    def create(self, request):
        s = StartAttemptSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        attempt = services.start_attempt(
            request.user, s.validated_data["quiz"], question_count=s.validated_data.get("question_count"),
            round_id=s.validated_data.get("round"),
        )
        log_activity(request.user, "attempt.start", target=attempt, request=request, quiz=attempt.quiz_id)
        return Response(QuizAttemptSerializer(attempt).data, status=201)

    def _solo(self, pk):
        return get_object_or_404(QuizAttempt, pk=pk, user=self.request.user, mode=AttemptMode.SOLO)

    @action(detail=True, methods=["get"])
    def current(self, request, pk=None):
        attempt, aq = services.current_question(self._solo(pk))
        if aq is None:
            attempt.refresh_from_db()
            return Response({"finished": True, "attempt": QuizAttemptSerializer(attempt).data})
        return Response({"finished": False, "question": serialize_live_question(aq, attempt),
                         "attempt": QuizAttemptSerializer(attempt).data})

    @action(detail=True, methods=["post"])
    def answer(self, request, pk=None):
        s = AnswerSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        attempt, answer = services.submit_answer(
            self._solo(pk), s.validated_data["attempt_question"], s.validated_data.get("option_ids"),
            skip=s.validated_data["skip"],
        )
        # Correctness is deliberately NOT revealed here.
        return Response({"accepted": True, "is_late": answer.is_late, "attempt": QuizAttemptSerializer(attempt).data})

    @action(detail=True, methods=["post"])
    def finish(self, request, pk=None):
        attempt = services.finish_attempt(self._solo(pk))
        attempt.refresh_from_db()
        return Response(QuizAttemptSerializer(attempt).data)

    @action(detail=True, methods=["get"])
    def review(self, request, pk=None):
        attempt = get_object_or_404(QuizAttempt, pk=pk, user=request.user)
        if attempt.is_open:
            return Response({"detail": "Review is available after the attempt is completed."}, status=403)
        allowed = attempt.quiz.show_answers_after or attempt.quiz.owner_id == request.user.id
        if not allowed:
            return Response({"detail": "The quiz author disabled answer review.", "attempt": QuizAttemptSerializer(attempt).data}, status=403)
        items = attempt.attempt_questions.select_related("question", "answer").prefetch_related(
            "question__options", "answer__selected_options"
        )
        return Response({"attempt": QuizAttemptSerializer(attempt).data,
                         "items": ReviewItemSerializer(items, many=True).data})
