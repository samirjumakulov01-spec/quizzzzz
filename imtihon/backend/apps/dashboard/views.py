from datetime import timedelta

from django.db.models import Avg, Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role, User
from apps.attempts.models import AttemptStatus, QuizAttempt
from apps.core.permissions import IsAdministrator, IsCreator
from apps.multiplayer.models import MultiplayerRoom
from apps.notifications.models import Notification
from apps.questions.models import Question
from apps.quizzes.models import ModerationStatus, Quiz, QuizAssignment, QuizStatus
from apps.results.models import QuizResult, UserAchievement
from apps.results.services import user_progress, user_summary


def _daily(qs, field="created_at", days=30):
    since = timezone.now() - timedelta(days=days)
    rows = (qs.filter(**{f"{field}__gte": since}).annotate(day=TruncDate(field)).values("day")
            .annotate(count=Count("id")).order_by("day"))
    return [{"date": r["day"].isoformat(), "count": r["count"]} for r in rows]


class StudentDashboardView(APIView):
    def get(self, request):
        user = request.user
        recent = QuizResult.objects.filter(user=user).select_related("quiz")[:5]
        assigned = QuizAssignment.objects.filter(student=user, quiz__status=QuizStatus.PUBLISHED).select_related("quiz")
        done_ids = set(QuizResult.objects.filter(user=user).values_list("quiz_id", flat=True))
        return Response({
            "summary": user_summary(user),
            "progress": user_progress(user, days=30),
            "in_progress": QuizAttempt.objects.filter(user=user, status=AttemptStatus.IN_PROGRESS, mode="solo").count(),
            "recent_results": [
                {"id": r.id, "quiz": r.quiz.title, "quiz_id": r.quiz_id, "percentage": float(r.percentage),
                 "passed": r.passed, "created_at": r.created_at} for r in recent
            ],
            "assigned": [
                {"id": a.id, "quiz_id": a.quiz_id, "quiz": a.quiz.title, "due_at": a.due_at,
                 "completed": a.quiz_id in done_ids} for a in assigned[:20]
            ],
            "achievements": UserAchievement.objects.filter(user=user).count(),
            "unread_notifications": Notification.objects.filter(user=user, is_read=False).count(),
        })


class CreatorDashboardView(APIView):
    permission_classes = [IsCreator]

    def get(self, request):
        user = request.user
        quizzes = Quiz.objects.filter(owner=user)
        results = QuizResult.objects.filter(quiz__owner=user)
        agg = results.aggregate(avg=Avg("percentage"), total=Count("id"), participants=Count("user", distinct=True))
        top = (quizzes.annotate(n=Count("results")).filter(n__gt=0).order_by("-n")[:5])
        return Response({
            "quizzes": quizzes.count(),
            "published": quizzes.filter(status=QuizStatus.PUBLISHED).count(),
            "drafts": quizzes.filter(status=QuizStatus.DRAFT).count(),
            "questions": Question.objects.filter(owner=user).count(),
            "results": agg["total"],
            "participants": agg["participants"],
            "average_percentage": float(round(agg["avg"] or 0, 2)),
            "rooms": MultiplayerRoom.objects.filter(host=user).count(),
            "activity": _daily(results),
            "top_quizzes": [{"id": q.id, "title": q.title, "results": q.n} for q in top],
            "recent_results": [
                {"id": r.id, "quiz": r.quiz.title, "user": r.user.username, "percentage": float(r.percentage),
                 "created_at": r.created_at}
                for r in results.select_related("quiz", "user").order_by("-created_at")[:8]
            ],
        })


class AdminDashboardView(APIView):
    permission_classes = [IsAdministrator]

    def get(self, request):
        week = timezone.now() - timedelta(days=7)
        users = User.objects.all()
        return Response({
            "users": users.count(),
            "active_users": users.filter(is_active=True).count(),
            "new_users_week": users.filter(date_joined__gte=week).count(),
            "roles": {r: users.filter(role=r).count() for r in Role.values},
            "quizzes": Quiz.objects.count(),
            "published_quizzes": Quiz.objects.filter(status=QuizStatus.PUBLISHED).count(),
            "pending_moderation": Quiz.objects.filter(moderation_status=ModerationStatus.PENDING).count(),
            "questions": Question.objects.count(),
            "attempts": QuizAttempt.objects.count(),
            "attempts_week": QuizAttempt.objects.filter(started_at__gte=week).count(),
            "completed_attempts": QuizAttempt.objects.filter(status=AttemptStatus.COMPLETED).count(),
            "average_percentage": float(round(QuizResult.objects.aggregate(a=Avg("percentage"))["a"] or 0, 2)),
            "rooms_live": MultiplayerRoom.objects.filter(status__in=["lobby", "question", "reveal"]).count(),
            "signups": _daily(users, field="date_joined"),
            "attempts_daily": _daily(QuizAttempt.objects.all(), field="started_at"),
        })
