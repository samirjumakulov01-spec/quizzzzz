import django_filters
from django.db import transaction
from django.db.models import Count
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from apps.administration.services import log_activity
from apps.core.permissions import IsCreator, IsOwnerOrAdmin
from apps.core.validators import validate_image_upload

from . import services
from .models import Question
from .serializers import QuestionListSerializer, QuestionSerializer


class QuestionFilter(django_filters.FilterSet):
    topic = django_filters.CharFilter(field_name="topic", lookup_expr="iexact")
    topic_contains = django_filters.CharFilter(field_name="topic", lookup_expr="icontains")
    tag = django_filters.CharFilter(method="filter_tag")
    collection = django_filters.NumberFilter(field_name="collections__id")
    quiz = django_filters.NumberFilter(field_name="quiz_links__quiz_id")
    not_in_quiz = django_filters.NumberFilter(method="filter_not_in_quiz")

    class Meta:
        model = Question
        fields = ["bank", "difficulty", "question_type", "source", "category"]

    def filter_tag(self, qs, name, value):
        # Portable (PostgreSQL + SQLite) JSON list search.
        return qs.filter(tags__icontains=f'"{value}"')

    def filter_not_in_quiz(self, qs, name, value):
        return qs.exclude(quiz_links__quiz_id=value)


class QuestionViewSet(viewsets.ModelViewSet):
    """CRUD for the caller's own questions. Unlimited storage, paginated listing."""

    permission_classes = [IsCreator, IsOwnerOrAdmin]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    filterset_class = QuestionFilter
    search_fields = ["text", "topic", "explanation"]
    ordering_fields = ["created_at", "updated_at", "difficulty", "points", "topic"]

    def get_queryset(self):
        qs = Question.objects.filter(owner=self.request.user).with_options()
        if self.action == "list":
            qs = qs.annotate(usage_count=Count("quiz_links", distinct=True)).order_by("-created_at", "-id")
        return qs.distinct()

    def get_serializer_class(self):
        return QuestionListSerializer if self.action == "list" else QuestionSerializer

    def _payload(self, serializer):
        data = dict(serializer.validated_data)
        data["options"] = [dict(o) for o in data.get("options", [])] if "options" in data else None
        if data.get("options") is None:
            data.pop("options", None)
        category = data.pop("category", None)
        if category is not None:
            data["category_id"] = category.pk
        return data

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = self._payload(serializer)
        bank = data.pop("bank", None)
        question = services.create_question(request.user, data, bank=bank)
        log_activity(request.user, "question.create", target=question, request=request)
        return Response(QuestionSerializer(question, context={"request": request}).data, status=201)

    def update(self, request, *args, **kwargs):
        question = self.get_object()
        serializer = self.get_serializer(question, data=request.data, partial=kwargs.get("partial", False))
        serializer.is_valid(raise_exception=True)
        question = services.update_question(question, self._payload(serializer))
        fresh = Question.objects.with_options().get(pk=question.pk)  # drop stale prefetch cache
        return Response(QuestionSerializer(fresh, context={"request": request}).data)

    def perform_destroy(self, instance):
        log_activity(self.request.user, "question.delete", target=instance, request=self.request)
        instance.delete()

    @action(detail=True, methods=["post"])
    def duplicate(self, request, pk=None):
        copy = services.duplicate_question(self.get_object(), request.user)
        return Response(QuestionSerializer(copy, context={"request": request}).data, status=201)

    @action(detail=True, methods=["post", "delete"], parser_classes=[MultiPartParser])
    def image(self, request, pk=None):
        question = self.get_object()
        if request.method == "DELETE":
            question.image.delete(save=False)
            question.image = None
            question.save(update_fields=["image", "updated_at"])
            return Response(status=204)
        file = request.FILES.get("image")
        if not file:
            return Response({"detail": "No image uploaded."}, status=400)
        validate_image_upload(file)
        question.image = file
        question.save(update_fields=["image", "updated_at"])
        return Response(QuestionSerializer(question, context={"request": request}).data)

    @action(detail=False, methods=["post"], url_path="bulk-delete")
    def bulk_delete(self, request):
        ids = request.data.get("ids") or []
        if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
            return Response({"detail": "ids must be a list of integers."}, status=400)
        with transaction.atomic():
            deleted, _ = Question.objects.filter(owner=request.user, id__in=ids).delete()
        log_activity(request.user, "question.bulk_delete", request=request, count=len(ids))
        return Response({"deleted": len(ids) if deleted else 0})

    @action(detail=False, methods=["get"])
    def topics(self, request):
        rows = (
            Question.objects.filter(owner=request.user).exclude(topic="")
            .values("topic").annotate(count=Count("id")).order_by("topic")
        )
        return Response(list(rows))

    @action(detail=False, methods=["post"])
    def preview(self, request):
        """Validate a question payload without saving (editor preview)."""
        clean, errors = services.clean_question_data(request.data)
        return Response({"valid": not errors, "errors": errors, "question": clean},
                        status=status.HTTP_200_OK)
