from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class ActivityLog(TimeStampedModel):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="activity_logs"
    )
    action = models.CharField(max_length=64, db_index=True)
    target_type = models.CharField(max_length=64, blank=True)
    target_id = models.CharField(max_length=64, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["actor", "-created_at"]),
            models.Index(fields=["target_type", "target_id"]),
        ]

    def __str__(self):
        return f"{self.action} by {self.actor_id}"


class PlatformSetting(TimeStampedModel):
    """Key/value platform configuration editable by administrators."""

    key = models.SlugField(max_length=64, unique=True)
    value = models.JSONField(default=dict, blank=True)
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["key"]

    def __str__(self):
        return self.key


DEFAULT_SETTINGS = {
    "allow_creator_signup": {"value": True, "description": "Allow users to self-register as creators."},
    "require_quiz_moderation": {"value": False, "description": "Public quizzes need admin approval."},
    "maintenance_mode": {"value": False, "description": "Show a maintenance banner on the frontend."},
    "default_language": {"value": "uz", "description": "Default UI language for new visitors."},
    "default_theme": {"value": "midnight", "description": "Default UI theme for new visitors."},
}


def get_setting(key):
    obj = PlatformSetting.objects.filter(key=key).first()
    if obj is not None:
        return obj.value.get("value") if isinstance(obj.value, dict) else obj.value
    return DEFAULT_SETTINGS.get(key, {}).get("value")
