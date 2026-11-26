from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class QuestionBank(TimeStampedModel):
    """A user's library of reusable questions. There is NO limit on its size."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="question_banks")
    name = models.CharField(max_length=150)
    description = models.CharField(max_length=500, blank=True)
    is_default = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_default", "name"]
        constraints = [
            models.UniqueConstraint(fields=["owner", "name"], name="uniq_bank_name_per_owner"),
            models.UniqueConstraint(
                fields=["owner"], condition=models.Q(is_default=True), name="one_default_bank_per_owner"
            ),
        ]

    def __str__(self):
        return self.name

    @classmethod
    def default_for(cls, user):
        bank = cls.objects.filter(owner=user, is_default=True).first()
        if bank is None:
            bank, _ = cls.objects.get_or_create(owner=user, name="My questions", defaults={"is_default": True})
        return bank


class QuestionCollection(TimeStampedModel):
    """A named, hand-picked set of questions (e.g. "Midterm candidates")."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="question_collections")
    name = models.CharField(max_length=150)
    description = models.CharField(max_length=500, blank=True)
    color = models.CharField(max_length=16, blank=True)
    questions = models.ManyToManyField("questions.Question", related_name="collections", blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["owner", "name"], name="uniq_collection_name_per_owner")]

    def __str__(self):
        return self.name
