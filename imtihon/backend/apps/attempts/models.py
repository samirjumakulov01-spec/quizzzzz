from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.models import TimeStampedModel

MAX_PER_ATTEMPT = 20


class AttemptStatus(models.TextChoices):
    IN_PROGRESS = "in_progress", "In progress"
    COMPLETED = "completed", "Completed"
    EXPIRED = "expired", "Expired"
    ABANDONED = "abandoned", "Abandoned"


class AttemptMode(models.TextChoices):
    SOLO = "solo", "Solo"
    MULTIPLAYER = "multiplayer", "Multiplayer"


class QuizAttempt(TimeStampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="attempts")
    quiz = models.ForeignKey("quizzes.Quiz", on_delete=models.CASCADE, related_name="attempts")
    mode = models.CharField(max_length=12, choices=AttemptMode.choices, default=AttemptMode.SOLO)
    room = models.ForeignKey(
        "multiplayer.MultiplayerRoom", null=True, blank=True, on_delete=models.SET_NULL, related_name="attempts"
    )
    status = models.CharField(max_length=12, choices=AttemptStatus.choices, default=AttemptStatus.IN_PROGRESS)
    question_count = models.PositiveSmallIntegerField()
    current_index = models.PositiveSmallIntegerField(default=0)
    started_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    completed_at = models.DateTimeField(null=True, blank=True)
    score = models.PositiveIntegerField(default=0)
    max_score = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-started_at"]
        indexes = [
            models.Index(fields=["user", "status"]),
            models.Index(fields=["quiz", "status"]),
            models.Index(fields=["status", "expires_at"]),
        ]
        constraints = [
            # Hard database-level guarantee of the 20-question rule.
            models.CheckConstraint(
                condition=Q(question_count__gte=1) & Q(question_count__lte=MAX_PER_ATTEMPT),
                name="attempt_question_count_1_20",
            ),
        ]

    @property
    def is_open(self):
        return self.status == AttemptStatus.IN_PROGRESS


class AttemptQuestion(TimeStampedModel):
    """A snapshot of one question served in an attempt (order, timing, points)."""

    attempt = models.ForeignKey(QuizAttempt, on_delete=models.CASCADE, related_name="attempt_questions")
    question = models.ForeignKey("questions.Question", on_delete=models.CASCADE, related_name="+")
    order = models.PositiveSmallIntegerField()
    option_order = models.JSONField(default=list)
    points = models.PositiveSmallIntegerField(default=1)
    time_limit = models.PositiveIntegerField(default=30)
    served_at = models.DateTimeField(null=True, blank=True)
    deadline = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["order"]
        constraints = [
            models.UniqueConstraint(fields=["attempt", "question"], name="uniq_attempt_question"),
            models.UniqueConstraint(fields=["attempt", "order"], name="uniq_attempt_order"),
            models.CheckConstraint(condition=Q(order__lt=MAX_PER_ATTEMPT), name="attempt_question_order_lt_20"),
        ]


class UserAnswer(TimeStampedModel):
    attempt = models.ForeignKey(QuizAttempt, on_delete=models.CASCADE, related_name="answers")
    attempt_question = models.OneToOneField(AttemptQuestion, on_delete=models.CASCADE, related_name="answer")
    selected_options = models.ManyToManyField("questions.AnswerOption", blank=True, related_name="+")
    is_correct = models.BooleanField(default=False)
    is_skipped = models.BooleanField(default=False)
    is_late = models.BooleanField(default=False)
    points_awarded = models.PositiveIntegerField(default=0)
    time_taken_ms = models.PositiveIntegerField(default=0)
    answered_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["attempt_question__order"]
        indexes = [models.Index(fields=["attempt", "is_correct"])]
