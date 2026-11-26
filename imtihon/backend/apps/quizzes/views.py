import json

from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import SAFE_METHODS
from rest_framework.response import Response

from apps.accounts.models import User
from apps.administration.services import log_activity
from apps.core.permissions import IsAdministrator, IsCreator, IsCreatorOrReadOnly, is_admin
from apps.core.throttles import ImportRateThrottle
from apps.core.validators import validate_image_upload
from apps.notifications.models import NotificationKind, notify
from apps.question_bank import importers
from apps.question_bank.services import export_questions_json
from apps.questions.models import Question
from apps.rounds.models import QuizRound

from . import services
from .models import Quiz, QuizAssignment, QuizCategory, QuizQuestion, QuizStatus
from .serializers import (
    AddQuestionsSerializer,
    AssignSerializer,
    MoveQuestionSerializer,
    QuizAssignmentSerializer,
    QuizCategorySerializer,
    QuizQuestionSerializer,
    QuizQuestionUpdateSerializer,
    QuizSerializer,
    ReorderSerializer,
)


class CategoryViewSet(viewsets.ModelViewSet):
    """Everyone can read active categories; only administrators manage them."""

    serializer_class = QuizCategorySerializer
    pagination_class = None
    search_fields = ["name"]

    def get_permissions(self):
        if self.request.method in SAFE_METHODS:
            from rest_framework.permissions import AllowAny

            return [AllowAny()]
        return [IsAdministrator()]

    def get_queryset(self):
        qs = QuizCategory.objects.annotate(
            quiz_count=Count("quizzes", filter=Q(quizzes__status=QuizStatus.PUBLISHED))
        ).order_by("name")
        if not is_admin(self.request.user):
            qs = qs.filter(is_active=True)
        return qs


class QuizViewSet(viewsets.ModelViewSet):
    """Quizzes.

    * ``GET /quizzes/`` - quizzes visible to the user (``?mine=1`` for own, ``?assigned=1``).
    * write operations - only the owner (or an admin), only creators can create.
    """

    serializer_class = QuizSerializer
    permission_classes = [IsCreatorOrReadOnly]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    filterset_fields = ["category", "status", "visibility"]
    search_fields = ["title", "description"]
    ordering_fields = ["created_at", "updated_at", "title", "published_at"]

    def get_queryset(self):
        user = self.request.user
        if self.action == "retrieve":
            # unlisted quizzes are reachable by direct link
            qs = Quiz.objects.playable_by(user, include_unlisted_id=self.kwargs.get("pk"))
        else:
            qs = Quiz.objects.visible_to(user)
        qs = qs.select_related("owner", "category")
        params = self.request.query_params
        if params.get("mine") in ("1", "true"):
            qs = qs.filter(owner=user)
        if params.get("assigned") in ("1", "true"):
            qs = qs.filter(assignments__student=user)
        return qs.annotate(
            question_count=Count("quiz_questions", distinct=True),
            round_count=Count("rounds", distinct=True),
            attempt_count=Count("attempts", distinct=True),
        ).order_by("-updated_at", "-id")

    def get_object(self):
        obj = super().get_object()
        if self.request.method not in SAFE_METHODS and self.action not in ("duplicate",):
            if obj.owner_id != self.request.user.id and not is_admin(self.request.user):
                raise PermissionDenied("Only the quiz owner can modify it.")
        return obj

    def _owned(self, pk):
        quiz = get_object_or_404(Quiz.objects.select_related("owner"), pk=pk)
        if quiz.owner_id != self.request.user.id and not is_admin(self.request.user):
            raise PermissionDenied("Only the quiz owner can do this.")
        return quiz

    def perform_create(self, serializer):
        quiz = serializer.save(owner=self.request.user)
        log_activity(self.request.user, "quiz.create", target=quiz, request=self.request)

    def perform_update(self, serializer):
        quiz = serializer.save()
        log_activity(self.request.user, "quiz.update", target=quiz, request=self.request)

    def perform_destroy(self, instance):
        log_activity(self.request.user, "quiz.delete", target=instance, request=self.request, title=instance.title)
        instance.delete()

    # ------------------------------------------------------------- lifecycle
    @action(detail=True, methods=["post"])
    def publish(self, request, pk=None):
        quiz = services.publish_quiz(self._owned(pk), request.user)
        log_activity(request.user, "quiz.publish", target=quiz, request=request)
        return Response(self.get_serializer(self.get_queryset().get(pk=quiz.pk)).data)

    @action(detail=True, methods=["post"])
    def unpublish(self, request, pk=None):
        quiz = self._owned(pk)
        quiz.status = QuizStatus.DRAFT
        quiz.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(self.get_queryset().get(pk=quiz.pk)).data)

    @action(detail=True, methods=["post"])
    def archive(self, request, pk=None):
        quiz = self._owned(pk)
        quiz.status = QuizStatus.ARCHIVED
        quiz.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(self.get_queryset().get(pk=quiz.pk)).data)

    @action(detail=True, methods=["post"], permission_classes=[IsCreator])
    def duplicate(self, request, pk=None):
        source = self.get_object()  # must at least be visible
        copy = services.duplicate_quiz(source, request.user)
        log_activity(request.user, "quiz.duplicate", target=copy, request=request, source=source.pk)
        return Response(self.get_serializer(self.get_queryset().get(pk=copy.pk)).data, status=201)

    @action(detail=True, methods=["post", "delete"], url_path="cover", parser_classes=[MultiPartParser])
    def cover(self, request, pk=None):
        quiz = self._owned(pk)
        if request.method == "DELETE":
            quiz.cover_image = None
        else:
            file = request.FILES.get("image")
            if not file:
                return Response({"detail": "No image uploaded."}, status=400)
            validate_image_upload(file)
            quiz.cover_image = file
        quiz.save(update_fields=["cover_image", "updated_at"])
        return Response(self.get_serializer(self.get_queryset().get(pk=quiz.pk)).data)

    # ------------------------------------------------------------- questions inside the quiz
    @action(detail=True, methods=["get"])
    def questions(self, request, pk=None):
        quiz = self._owned(pk)
        links = quiz.quiz_questions.select_related("question", "round", "quiz").prefetch_related("question__options")
        return Response(QuizQuestionSerializer(links, many=True, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="add-questions")
    def add_questions(self, request, pk=None):
        quiz = self._owned(pk)
        s = AddQuestionsSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        ids = s.validated_data["question_ids"]
        questions = list(Question.objects.filter(owner=quiz.owner, id__in=ids))
        if len(questions) != len(set(ids)):
            return Response({"detail": "Some questions do not exist or are not in the owner's bank."}, status=400)
        round_obj = None
        if s.validated_data.get("round"):
            round_obj = get_object_or_404(QuizRound, pk=s.validated_data["round"], quiz=quiz)
        added = services.attach_questions_to_quiz(quiz, questions, round_obj=round_obj)
        return Response({"added": added, "total": quiz.quiz_questions.count()})

    @action(detail=True, methods=["patch", "delete"], url_path=r"questions/(?P<link_id>\d+)")
    def question_link(self, request, pk=None, link_id=None):
        quiz = self._owned(pk)
        link = get_object_or_404(QuizQuestion, pk=link_id, quiz=quiz)
        if request.method == "DELETE":
            link.delete()
            return Response(status=204)
        s = QuizQuestionUpdateSerializer(link, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(QuizQuestionSerializer(link, context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def reorder(self, request, pk=None):
        quiz = self._owned(pk)
        s = ReorderSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        services.reorder_quiz_questions(quiz, s.validated_data["ids"])
        return Response({"ok": True})

    @action(detail=True, methods=["post"], url_path="move-question")
    def move_question(self, request, pk=None):
        quiz = self._owned(pk)
        s = MoveQuestionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        round_obj = None
        if s.validated_data.get("round"):
            round_obj = get_object_or_404(QuizRound, pk=s.validated_data["round"], quiz=quiz)
        link = services.move_question(quiz, s.validated_data["link_id"], round_obj, s.validated_data.get("position"))
        return Response(QuizQuestionSerializer(link, context={"request": request}).data)

    # ------------------------------------------------------------- import / export
    @action(detail=True, methods=["get"])
    def export(self, request, pk=None):
        quiz = self._owned(pk)
        payload = export_questions_json(None, quiz=quiz)
        stamp = timezone.now().strftime("%Y%m%d-%H%M")
        resp = HttpResponse(json.dumps(payload, ensure_ascii=False, indent=2), content_type="application/json")
        resp["Content-Disposition"] = f'attachment; filename="quiz-{quiz.pk}-{stamp}.json"'
        return resp

    @action(detail=True, methods=["post"], url_path="import-json", parser_classes=[MultiPartParser],
            throttle_classes=[ImportRateThrottle])
    def import_json(self, request, pk=None):
        quiz = self._owned(pk)
        return self._import_json(request, quiz)

    @action(detail=False, methods=["post"], url_path="import-json", parser_classes=[MultiPartParser],
            permission_classes=[IsCreator], throttle_classes=[ImportRateThrottle])
    def import_new(self, request):
        return self._import_json(request, None)

    def _import_json(self, request, quiz):
        uploaded = request.FILES.get("file")
        if not uploaded:
            return Response({"detail": "No file uploaded (field name: file)."}, status=400)
        try:
            raw = importers.validate_upload(uploaded, (".json",))
        except importers.ImportFileError as exc:
            return Response({"detail": str(exc)}, status=400)
        report = importers.parse_json(raw)
        if report.file_errors and not report.rows:
            return Response({"detail": " ".join(report.file_errors)}, status=400)
        quiz, result = services.import_quiz_json(request.user, report, quiz=quiz)
        log_activity(request.user, "quiz.import_json", target=quiz, request=request, **result["summary"])
        return Response({"quiz": self.get_serializer(self.get_queryset().get(pk=quiz.pk)).data, **result}, status=201)

    # ------------------------------------------------------------- assignments
    @action(detail=True, methods=["get", "post"])
    def assignments(self, request, pk=None):
        quiz = self._owned(pk)
        if request.method == "GET":
            qs = quiz.assignments.select_related("student", "quiz")
            return Response(QuizAssignmentSerializer(qs, many=True).data)
        s = AssignSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        emails = {e.lower() for e in s.validated_data["emails"]}
        students = list(User.objects.filter(email__in=emails, is_active=True))
        created = 0
        with transaction.atomic():
            for student in students:
                _, was_created = QuizAssignment.objects.update_or_create(
                    quiz=quiz, student=student,
                    defaults={"assigned_by": request.user, "due_at": s.validated_data.get("due_at"),
                              "note": s.validated_data.get("note", "")},
                )
                if was_created:
                    created += 1
                    notify(student, f"New quiz assigned: {quiz.title}", s.validated_data.get("note", ""),
                           kind=NotificationKind.ASSIGNMENT, quiz_id=quiz.id)
        unknown = sorted(emails - {u.email for u in students})
        return Response({"assigned": created, "unknown_emails": unknown}, status=201)

    @action(detail=True, methods=["delete"], url_path=r"assignments/(?P<assignment_id>\d+)")
    def remove_assignment(self, request, pk=None, assignment_id=None):
        quiz = self._owned(pk)
        get_object_or_404(QuizAssignment, pk=assignment_id, quiz=quiz).delete()
        return Response(status=204)


class MyAssignmentsViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = QuizAssignmentSerializer

    def get_queryset(self):
        return QuizAssignment.objects.filter(student=self.request.user, quiz__status=QuizStatus.PUBLISHED).select_related("quiz", "student")
