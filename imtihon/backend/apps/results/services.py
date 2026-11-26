from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Avg, Count, F, Max, Q, Sum
from django.db.models.functions import TruncDate
from django.utils.translation import gettext as _

from apps.attempts.models import AttemptQuestion, AttemptStatus, QuizAttempt, UserAnswer
from apps.notifications.models import NotificationKind, notify

from .models import Achievement, QuizResult, UserAchievement

DEFAULT_ACHIEVEMENTS = [
    {"code": "first-steps", "name": "First steps", "description": "Complete your first quiz.", "icon": "flag",
     "rule": {"type": "attempts", "threshold": 1}},
    {"code": "dedicated", "name": "Dedicated learner", "description": "Complete 10 quizzes.", "icon": "book",
     "rule": {"type": "attempts", "threshold": 10}},
    {"code": "marathon", "name": "Marathon", "description": "Complete 50 quizzes.", "icon": "medal",
     "rule": {"type": "attempts", "threshold": 50}},
    {"code": "perfectionist", "name": "Perfectionist", "description": "Score 100% on a quiz.", "icon": "star",
     "rule": {"type": "perfect", "threshold": 1}},
    {"code": "sharp-mind", "name": "Sharp mind", "description": "Score 100% five times.", "icon": "zap",
     "rule": {"type": "perfect", "threshold": 5}},
    {"code": "team-player", "name": "Team player", "description": "Finish a multiplayer game.", "icon": "users",
     "rule": {"type": "multiplayer", "threshold": 1}},
    {"code": "champion", "name": "Champion", "description": "Win a multiplayer game.", "icon": "trophy",
     "rule": {"type": "multiplayer_wins", "threshold": 1}},
]


def ensure_default_achievements():
    for item in DEFAULT_ACHIEVEMENTS:
        Achievement.objects.get_or_create(code=item["code"], defaults=item)


def _pct(score, max_score):
    if not max_score:
        return Decimal("0.00")
    return (Decimal(score) * 100 / Decimal(max_score)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@transaction.atomic
def create_result(attempt):
    answers = list(attempt.answers.all())
    correct = sum(1 for a in answers if a.is_correct)
    unanswered = attempt.question_count - sum(1 for a in answers if not a.is_skipped)
    incorrect = attempt.question_count - correct - unanswered
    end = attempt.completed_at or attempt.updated_at
    time_spent = max(0, int((end - attempt.started_at).total_seconds()))
    pct = _pct(attempt.score, attempt.max_score)
    result, _created = QuizResult.objects.update_or_create(
        attempt=attempt,
        defaults=dict(
            user=attempt.user, quiz=attempt.quiz, score=attempt.score, max_score=attempt.max_score, percentage=pct,
            correct_count=correct, incorrect_count=max(0, incorrect), unanswered_count=max(0, unanswered),
            total_questions=attempt.question_count, time_spent_seconds=time_spent,
            passed=pct >= attempt.quiz.pass_percentage,
        ),
    )
    award_achievements(attempt.user)
    if attempt.quiz.owner_id != attempt.user_id and attempt.mode == "solo":
        notify(attempt.quiz.owner, _("New result for %(q)s") % {"q": attempt.quiz.title},
               f"{attempt.user.username}: {pct}%", kind=NotificationKind.RESULT, quiz_id=attempt.quiz_id,
               result_id=result.id)
    return result


def award_achievements(user, *, multiplayer_win=False):
    ensure_default_achievements()
    owned = set(UserAchievement.objects.filter(user=user).values_list("achievement__code", flat=True))
    stats = QuizResult.objects.filter(user=user).aggregate(
        attempts=Count("id"), perfect=Count("id", filter=Q(percentage__gte=100)),
        multiplayer=Count("id", filter=Q(attempt__mode="multiplayer")),
    )
    wins = UserAchievement.objects.filter(user=user, achievement__code="champion").exists() or multiplayer_win
    new = []
    for ach in Achievement.objects.filter(is_active=True).exclude(code__in=owned):
        rule = ach.rule or {}
        kind, threshold = rule.get("type"), int(rule.get("threshold", 1))
        ok = (
            (kind == "attempts" and stats["attempts"] >= threshold)
            or (kind == "perfect" and stats["perfect"] >= threshold)
            or (kind == "multiplayer" and stats["multiplayer"] >= threshold)
            or (kind == "multiplayer_wins" and wins)
        )
        if ok:
            UserAchievement.objects.get_or_create(user=user, achievement=ach)
            notify(user, _("Achievement unlocked: %(a)s") % {"a": ach.name}, ach.description,
                   kind=NotificationKind.ACHIEVEMENT, achievement=ach.code)
            new.append(ach.code)
    return new


# --------------------------------------------------------------------------- analytics
def user_summary(user):
    qs = QuizResult.objects.filter(user=user)
    agg = qs.aggregate(
        total=Count("id"), avg=Avg("percentage"), best=Max("percentage"), passed=Count("id", filter=Q(passed=True)),
        correct=Sum("correct_count"), incorrect=Sum("incorrect_count"), unanswered=Sum("unanswered_count"),
        time=Sum("time_spent_seconds"),
    )
    started = QuizAttempt.objects.filter(user=user).exclude(status=AttemptStatus.IN_PROGRESS).count()
    completed = QuizAttempt.objects.filter(user=user, status=AttemptStatus.COMPLETED).count()
    return {
        "total_results": agg["total"],
        "average_percentage": float(round(agg["avg"] or 0, 2)),
        "best_percentage": float(agg["best"] or 0),
        "passed": agg["passed"],
        "correct_answers": agg["correct"] or 0,
        "incorrect_answers": agg["incorrect"] or 0,
        "unanswered": agg["unanswered"] or 0,
        "time_spent_seconds": agg["time"] or 0,
        "completion_rate": round(completed * 100 / started, 2) if started else 0.0,
    }


def user_progress(user, days=90):
    rows = (
        QuizResult.objects.filter(user=user).annotate(day=TruncDate("created_at")).values("day")
        .annotate(avg=Avg("percentage"), count=Count("id")).order_by("day")
    )
    return [{"date": r["day"].isoformat(), "average_percentage": float(round(r["avg"], 2)), "count": r["count"]}
            for r in rows][-days:]


def quiz_statistics(quiz):
    results = QuizResult.objects.filter(quiz=quiz)
    agg = results.aggregate(
        total=Count("id"), avg=Avg("percentage"), best=Max("percentage"), avg_time=Avg("time_spent_seconds"),
        passed=Count("id", filter=Q(passed=True)), participants=Count("user", distinct=True),
    )
    started = QuizAttempt.objects.filter(quiz=quiz).count()
    completed = QuizAttempt.objects.filter(quiz=quiz, status=AttemptStatus.COMPLETED).count()
    per_question = (
        AttemptQuestion.objects.filter(attempt__quiz=quiz, attempt__status__in=[AttemptStatus.COMPLETED, AttemptStatus.EXPIRED])
        .values("question_id", text=F("question__text"))
        .annotate(
            served=Count("id"),
            correct=Count("id", filter=Q(answer__is_correct=True)),
            unanswered=Count("id", filter=Q(answer__isnull=True) | Q(answer__is_skipped=True)),
            avg_time_ms=Avg("answer__time_taken_ms"),
        )
        .order_by("question_id")
    )
    questions = []
    for row in per_question:
        served = row["served"] or 1
        questions.append({
            "question_id": row["question_id"], "text": row["text"][:200], "served": row["served"],
            "correct": row["correct"], "incorrect": row["served"] - row["correct"] - row["unanswered"],
            "unanswered": row["unanswered"], "correct_rate": round(row["correct"] * 100 / served, 2),
            "avg_time_seconds": round((row["avg_time_ms"] or 0) / 1000, 2),
        })
    distribution = [0] * 10
    for pct in results.values_list("percentage", flat=True):
        distribution[min(9, int(pct // 10))] += 1
    return {
        "quiz_id": quiz.id, "title": quiz.title, "results": agg["total"], "participants": agg["participants"],
        "average_percentage": float(round(agg["avg"] or 0, 2)), "best_percentage": float(agg["best"] or 0),
        "average_time_seconds": round(agg["avg_time"] or 0, 1), "passed": agg["passed"],
        "pass_rate": round(agg["passed"] * 100 / agg["total"], 2) if agg["total"] else 0.0,
        "completion_rate": round(completed * 100 / started, 2) if started else 0.0,
        "score_distribution": [{"range": f"{i * 10}-{i * 10 + 9 if i < 9 else 100}", "count": c}
                               for i, c in enumerate(distribution)],
        "questions": questions,
    }


def answer_breakdown(user):
    qs = UserAnswer.objects.filter(attempt__user=user)
    return {
        "by_difficulty": list(
            qs.values(difficulty=F("attempt_question__question__difficulty"))
            .annotate(total=Count("id"), correct=Count("id", filter=Q(is_correct=True))).order_by("difficulty")
        ),
        "by_topic": list(
            qs.exclude(attempt_question__question__topic="")
            .values(topic=F("attempt_question__question__topic"))
            .annotate(total=Count("id"), correct=Count("id", filter=Q(is_correct=True))).order_by("-total")[:12]
        ),
    }
