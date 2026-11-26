import secrets

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import TimeStampedModel

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I confusion


def generate_room_code(length=6):
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(length))


class RoomStatus(models.TextChoices):
    LOBBY = "lobby", "Lobby"
    QUESTION = "question", "Question in progress"
    REVEAL = "reveal", "Showing answer"
    FINISHED = "finished", "Finished"
    CANCELLED = "cancelled", "Cancelled"


class MultiplayerRoom(TimeStampedModel):
    code = models.CharField(max_length=8, unique=True, db_index=True)
    host = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="hosted_rooms")
    quiz = models.ForeignKey("quizzes.Quiz", on_delete=models.CASCADE, related_name="rooms")
    status = models.CharField(max_length=10, choices=RoomStatus.choices, default=RoomStatus.LOBBY, db_index=True)
    question_count = models.PositiveSmallIntegerField(default=10)
    question_ids = models.JSONField(default=list, blank=True)
    current_index = models.SmallIntegerField(default=-1)
    question_started_at = models.DateTimeField(null=True, blank=True)
    question_deadline = models.DateTimeField(null=True, blank=True)
    max_participants = models.PositiveSmallIntegerField(default=50)
    host_plays = models.BooleanField(default=False)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(question_count__gte=1) & Q(question_count__lte=20), name="room_question_count_1_20"
            ),
        ]

    def __str__(self):
        return self.code

    @property
    def group_name(self):
        return f"room_{self.code}"


class MultiplayerParticipant(TimeStampedModel):
    room = models.ForeignKey(MultiplayerRoom, on_delete=models.CASCADE, related_name="participants")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="room_participations")
    nickname = models.CharField(max_length=40)
    attempt = models.OneToOneField(
        "attempts.QuizAttempt", null=True, blank=True, on_delete=models.SET_NULL, related_name="participant"
    )
    score = models.PositiveIntegerField(default=0)
    correct_count = models.PositiveSmallIntegerField(default=0)
    is_connected = models.BooleanField(default=False)
    is_kicked = models.BooleanField(default=False)

    class Meta:
        ordering = ["-score", "created_at"]
        constraints = [
            models.UniqueConstraint(fields=["room", "user"], name="uniq_room_participant"),
            models.UniqueConstraint(fields=["room", "nickname"], name="uniq_room_nickname"),
        ]
