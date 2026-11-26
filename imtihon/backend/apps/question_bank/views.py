import json

from django.db.models import Count
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.administration.services import log_activity
from apps.core.permissions import IsCreator, IsOwnerOrAdmin
from apps.core.throttles import ImportRateThrottle
from apps.questions.models import Question

from . import importers, services
from .models import QuestionBank, QuestionCollection
from .serializers import (
    ImportCommitSerializer,
    QuestionBankSerializer,
    QuestionCollectionSerializer,
    QuestionIdsSerializer,
)


class QuestionBankViewSet(viewsets.ModelViewSet):
    serializer_class = QuestionBankSerializer
    permission_classes = [IsCreator, IsOwnerOrAdmin]
    pagination_class = None

    def get_queryset(self):
        QuestionBank.default_for(self.request.user)
        return QuestionBank.objects.filter(owner=self.request.user).annotate(question_count=Count("questions")).order_by("-is_default", "name")

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    def destroy(self, request, *args, **kwargs):
        bank = self.get_object()
        if bank.is_default:
            return Response({"detail": "The default bank cannot be deleted."}, status=400)
        # questions are kept and moved to the default bank
        Question.objects.filter(bank=bank).update(bank=QuestionBank.default_for(request.user))
        bank.delete()
        return Response(status=204)


class QuestionCollectionViewSet(viewsets.ModelViewSet):
    serializer_class = QuestionCollectionSerializer
    permission_classes = [IsCreator, IsOwnerOrAdmin]
    pagination_class = None

    def get_queryset(self):
        return QuestionCollection.objects.filter(owner=self.request.user).annotate(question_count=Count("questions")).order_by("name")

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    @action(detail=True, methods=["post"], url_path="add-questions")
    def add_questions(self, request, pk=None):
        collection = self.get_object()
        s = QuestionIdsSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        collection.questions.add(*s.validated_data["question_ids"])
        return Response({"question_count": collection.questions.count()})

    @action(detail=True, methods=["post"], url_path="remove-questions")
    def remove_questions(self, request, pk=None):
        collection = self.get_object()
        s = QuestionIdsSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        collection.questions.remove(*s.validated_data["question_ids"])
        return Response({"question_count": collection.questions.count()})


def _resolve_targets(user, data):
    from apps.quizzes.models import Quiz
    from apps.rounds.models import QuizRound

    bank = quiz = round_obj = None
    if data.get("bank"):
        bank = get_object_or_404(QuestionBank, pk=data["bank"], owner=user)
    if data.get("quiz"):
        qs = Quiz.objects.all() if user.is_admin_role else Quiz.objects.filter(owner=user)
        quiz = get_object_or_404(qs, pk=data["quiz"])
    if data.get("round"):
        if quiz is None:
            from apps.core.exceptions import DomainError

            raise DomainError("A round requires a quiz.")
        round_obj = get_object_or_404(QuizRound, pk=data["round"], quiz=quiz)
    return bank, quiz, round_obj


class ImportPreviewView(APIView):
    """Parse an uploaded CSV/TSV/JSON file and return a row-by-row preview.

    Nothing is saved. Optional form fields: ``delimiter``, ``has_header``
    (true/false) and ``mapping`` (JSON object of column indexes)."""

    permission_classes = [IsCreator]
    parser_classes = [MultiPartParser]
    throttle_classes = [ImportRateThrottle]

    def post(self, request):
        uploaded = request.FILES.get("file")
        if not uploaded:
            return Response({"detail": "No file uploaded (field name: file)."}, status=400)
        fmt = (request.data.get("format") or "").lower()
        name = uploaded.name.lower()
        if not fmt:
            fmt = "json" if name.endswith(".json") else "csv"
        try:
            if fmt == "json":
                raw = importers.validate_upload(uploaded, (".json",))
                report = importers.parse_json(raw)
            else:
                raw = importers.validate_upload(uploaded, (".csv", ".tsv", ".txt"))
                mapping = request.data.get("mapping")
                if mapping:
                    try:
                        mapping = json.loads(mapping) if isinstance(mapping, str) else mapping
                    except json.JSONDecodeError:
                        return Response({"detail": "mapping must be valid JSON."}, status=400)
                has_header = request.data.get("has_header")
                has_header = None if has_header in (None, "", "auto") else str(has_header).lower() in ("1", "true", "yes")
                report = importers.parse_csv(
                    raw, delimiter=request.data.get("delimiter") or None, mapping=mapping, has_header=has_header
                )
        except importers.ImportFileError as exc:
            return Response({"detail": str(exc)}, status=400)
        importers.mark_duplicates(report, request.user)
        return Response(report.as_dict())


class ImportCommitView(APIView):
    """Save the (optionally user-corrected) preview rows. Invalid rows are
    returned with errors so they can be fixed and retried."""

    permission_classes = [IsCreator]
    throttle_classes = [ImportRateThrottle]

    def post(self, request):
        s = ImportCommitSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        bank, quiz, round_obj = _resolve_targets(request.user, s.validated_data)
        result = services.commit_import(
            request.user, s.validated_data["rows"], bank=bank, quiz=quiz, round_obj=round_obj,
            skip_duplicates=s.validated_data["skip_duplicates"], source=s.validated_data["source"],
        )
        log_activity(request.user, "question.import", target=quiz, request=request, **result["summary"])
        return Response(result, status=201 if result["created"] else 200)


class ExportView(APIView):
    """Export questions as JSON (lossless, re-importable) or CSV.

    Query params: ``type=json|csv``, ``ids=1,2,3`` or ``bank=`` / ``collection=``."""

    permission_classes = [IsCreator]

    def get(self, request):
        qs = Question.objects.filter(owner=request.user).with_options()
        if ids := request.query_params.get("ids"):
            try:
                qs = qs.filter(id__in=[int(i) for i in ids.split(",") if i.strip()])
            except ValueError:
                return Response({"detail": "ids must be integers."}, status=400)
        if bank := request.query_params.get("bank"):
            qs = qs.filter(bank_id=bank)
        if collection := request.query_params.get("collection"):
            qs = qs.filter(collections__id=collection)
        stamp = timezone.now().strftime("%Y%m%d-%H%M")
        if request.query_params.get("type") == "csv":
            resp = HttpResponse(services.export_questions_csv(qs), content_type="text/csv; charset=utf-8")
            resp["Content-Disposition"] = f'attachment; filename="imtihon-questions-{stamp}.csv"'
            return resp
        payload = services.export_questions_json(qs)
        resp = HttpResponse(json.dumps(payload, ensure_ascii=False, indent=2), content_type="application/json")
        resp["Content-Disposition"] = f'attachment; filename="imtihon-questions-{stamp}.json"'
        return resp
