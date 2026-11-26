from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class NotificationKind(models.TextChoices):
    INFO = "info", "Info"
    ASSIGNMENT = "assignment", "Assignment"
    RESULT = "result", "Result"
    ACHIEVEMENT = "achievement", "Achievement"
    MODERATION = "moderation", "Moderation"
    SYSTEM = "system", "System"


class Notification(TimeStampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=12, choices=NotificationKind.choices, default=NotificationKind.INFO)
    title = models.CharField(max_length=200)
    message = models.TextField(blank=True, max_length=2000)
    data = models.JSONField(default=dict, blank=True)
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "is_read", "-created_at"])]


def notify(user, title, message="", kind=NotificationKind.INFO, **data):
    return Notification.objects.create(user=user, title=title, message=message, kind=kind, data=data)
