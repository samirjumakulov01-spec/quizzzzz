"""Administrator-only endpoints. Every view uses ``IsAdministrator`` which checks
the role stored in the database - never anything sent by the client."""
import csv

import django_filters
from django.db import transaction
from django.db.models import Avg, Count, Q
from django.http import HttpResponse
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role, User
from apps.accounts.serializers import UserSerializer
from apps.accounts.services import blacklist_all_tokens
from apps.core.permissions import IsAdministrator
from apps.notifications.models import NotificationKind, notify
from apps.quizzes.models import ModerationStatus, Quiz, QuizStatus
from apps.quizzes.serializers import QuizSerializer
from apps.results.models import QuizResult

from .models import DEFAULT_SETTINGS, ActivityLog, PlatformSetting
from .services import log_activity


class AdminUserUpdateSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=Role.choices, required=False)
    is_active = serializers.BooleanField(required=False)


class AdminUserViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAdministrator]
    serializer_class = UserSerializer
    filterset_fields = ["role", "is_active"]
    search_fields = ["email", "username", "profile__full_name"]
    ordering_fields = ["date_joined", "last_login", "email"]

    def get_queryset(self):
        return User.objects.select_related("profile", "preferences")

    def partial_update(self, request, pk=None):
        user = self.get_object()
        s = AdminUserUpdateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        if user.pk == request.user.pk and (
            s.validated_data.get("role", user.role) != Role.ADMIN or s.validated_data.get("is_active") is False
        ):
            return Response({"detail": "You cannot demote or deactivate your own account."}, status=400)
        with transaction.atomic():
            changes = {}
            for field, value in s.validated_data.items():
                if getattr(user, field) != value:
                    changes[field] = [getattr(user, field), value]
                    setattr(user, field, value)
            user.save()
            if s.validated_data.get("is_active") is False:
                blacklist_all_tokens(user)
        log_activity(request.user, "admin.user_update", target=user, request=request, changes=changes)
        if "role" in changes:
            notify(user, "Your role was changed", f"New role: {user.get_role_display()}", kind=NotificationKind.SYSTEM)
        return Response(UserSerializer(user).data)


class ModerationSerializer(serializers.Serializer):
    moderation_status = serializers.ChoiceField(choices=ModerationStatus.choices)
    note = serializers.CharField(required=False, allow_blank=True, max_length=500)


class AdminQuizViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAdministrator]
    serializer_class = QuizSerializer
    filterset_fields = ["status", "visibility", "moderation_status", "category"]
    search_fields = ["title", "owner__email"]

    def get_queryset(self):
        return Quiz.objects.select_related("owner", "category").annotate(
            question_count=Count("quiz_questions", distinct=True), attempt_count=Count("attempts", distinct=True)
        ).order_by("-updated_at", "-id")

    @action(detail=True, methods=["post"])
    def moderate(self, request, pk=None):
        quiz = self.get_object()
        s = ModerationSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        quiz.moderation_status = s.validated_data["moderation_status"]
        quiz.moderation_note = s.validated_data.get("note", "")
        quiz.save(update_fields=["moderation_status", "moderation_note", "updated_at"])
        log_activity(request.user, "admin.quiz_moderate", target=quiz, request=request, status=quiz.moderation_status)
        notify(quiz.owner, f"Moderation: {quiz.title}", f"{quiz.get_moderation_status_display()}. {quiz.moderation_note}",
               kind=NotificationKind.MODERATION, quiz_id=quiz.id)
        return Response(self.get_serializer(self.get_queryset().get(pk=quiz.pk)).data)

    def perform_destroy(self, instance):
        log_activity(self.request.user, "admin.quiz_delete", target=instance, request=self.request, title=instance.title)
        instance.delete()


class ActivityLogSerializer(serializers.ModelSerializer):
    actor_email = serializers.EmailField(source="actor.email", read_only=True, default=None)

    class Meta:
        model = ActivityLog
        fields = ["id", "actor", "actor_email", "action", "target_type", "target_id", "metadata", "ip_address", "created_at"]


class ActivityLogFilter(django_filters.FilterSet):
    action = django_filters.CharFilter(lookup_expr="istartswith")
    since = django_filters.DateTimeFilter(field_name="created_at", lookup_expr="gte")

    class Meta:
        model = ActivityLog
        fields = ["actor", "action", "target_type"]


class ActivityLogViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAdministrator]
    serializer_class = ActivityLogSerializer
    filterset_class = ActivityLogFilter
    search_fields = ["action", "actor__email", "target_id"]

    def get_queryset(self):
        return ActivityLog.objects.select_related("actor")


class PlatformSettingSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlatformSetting
        fields = ["key", "value", "description", "updated_at"]
        read_only_fields = ["key", "updated_at"]


class PlatformSettingsView(APIView):
    permission_classes = [IsAdministrator]

    def get(self, request):
        for key, meta in DEFAULT_SETTINGS.items():
            PlatformSetting.objects.get_or_create(
                key=key, defaults={"value": {"value": meta["value"]}, "description": meta["description"]}
            )
        return Response(PlatformSettingSerializer(PlatformSetting.objects.all(), many=True).data)

    def patch(self, request):
        updates = request.data if isinstance(request.data, dict) else {}
        unknown = set(updates) - set(DEFAULT_SETTINGS)
        if unknown:
            return Response({"detail": f"Unknown settings: {sorted(unknown)}"}, status=400)
        for key, value in updates.items():
            expected = type(DEFAULT_SETTINGS[key]["value"])
            if not isinstance(value, expected):
                return Response({"detail": f"{key} must be {expected.__name__}."}, status=400)
            PlatformSetting.objects.update_or_create(
                key=key, defaults={"value": {"value": value}, "description": DEFAULT_SETTINGS[key]["description"]}
            )
        log_activity(request.user, "admin.settings_update", request=request, keys=sorted(updates))
        return self.get(request)


class ReportsView(APIView):
    """Platform report; ``?type=csv`` downloads per-quiz figures."""

    permission_classes = [IsAdministrator]

    def get(self, request):
        rows = list(
            Quiz.objects.filter(status=QuizStatus.PUBLISHED).select_related("owner")
            .annotate(results_n=Count("results"), avg=Avg("results__percentage"),
                      passed=Count("results", filter=Q(results__passed=True)))
            .order_by("-results_n")[:500]
        )
        data = [{"quiz_id": q.id, "title": q.title, "owner": q.owner.email, "results": q.results_n,
                 "average_percentage": float(round(q.avg or 0, 2)), "passed": q.passed} for q in rows]
        if request.query_params.get("type") == "csv":
            resp = HttpResponse(content_type="text/csv; charset=utf-8")
            resp["Content-Disposition"] = 'attachment; filename="imtihon-report.csv"'
            resp.write("﻿")
            writer = csv.DictWriter(resp, fieldnames=list(data[0].keys()) if data else ["quiz_id"])
            writer.writeheader()
            writer.writerows(data)
            return resp
        totals = QuizResult.objects.aggregate(n=Count("id"), avg=Avg("percentage"))
        return Response({"quizzes": data, "total_results": totals["n"],
                         "average_percentage": float(round(totals["avg"] or 0, 2))})
