import hashlib
import re
import unicodedata

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel
from apps.core.validators import validate_image_upload


class QuestionType(models.TextChoices):
    SINGLE = "single", _("Single choice")
    MULTIPLE = "multiple", _("Multiple choice")
    TRUE_FALSE = "true_false", _("True / False")


class Difficulty(models.TextChoices):
    EASY = "easy", _("Easy")
    MEDIUM = "medium", _("Medium")
    HARD = "hard", _("Hard")


class QuestionSource(models.TextChoices):
    MANUAL = "manual", _("Manual")
    CSV = "csv", "CSV"
    JSON = "json", "JSON"
    AI = "ai", "AI"
    DUPLICATE = "duplicate", _("Duplicate")


_ws = re.compile(r"\s+")


def normalize_text(value):
    value = unicodedata.normalize("NFKC", str(value or "")).strip().lower()
    return _ws.sub(" ", value)


def compute_content_hash(text, option_texts):
    payload = normalize_text(text) + "||" + "|".join(sorted(normalize_text(t) for t in option_texts))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class QuestionQuerySet(models.QuerySet):
    def owned_by(self, user):
        if user.is_admin_role:
            return self.all()
        return self.filter(owner=user)

    def with_options(self):
        return self.select_related("bank", "owner").prefetch_related("options")


class Question(TimeStampedModel):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="questions")
    bank = models.ForeignKey(
        "question_bank.QuestionBank", null=True, blank=True, on_delete=models.SET_NULL, related_name="questions"
    )
    question_type = models.CharField(max_length=12, choices=QuestionType.choices, default=QuestionType.SINGLE)
    text = models.TextField(max_length=5000)
    image = models.ImageField(upload_to="question_images/", null=True, blank=True, validators=[validate_image_upload])
    image_url = models.URLField(blank=True, max_length=1000)
    explanation = models.TextField(blank=True, max_length=5000)
    difficulty = models.CharField(max_length=8, choices=Difficulty.choices, default=Difficulty.MEDIUM, db_index=True)
    points = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(1000)])
    time_limit = models.PositiveIntegerField(
        null=True, blank=True, validators=[MinValueValidator(5), MaxValueValidator(3600)], help_text="Seconds"
    )
    topic = models.CharField(max_length=120, blank=True, db_index=True)
    category = models.ForeignKey(
        "quizzes.QuizCategory", null=True, blank=True, on_delete=models.SET_NULL, related_name="questions"
    )
    tags = models.JSONField(default=list, blank=True)
    source = models.CharField(max_length=10, choices=QuestionSource.choices, default=QuestionSource.MANUAL)
    content_hash = models.CharField(max_length=64, db_index=True, blank=True)

    objects = QuestionQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["owner", "-created_at"]),
            models.Index(fields=["owner", "content_hash"]),
            models.Index(fields=["owner", "topic"]),
            models.Index(fields=["owner", "difficulty"]),
        ]
        constraints = [
            models.CheckConstraint(condition=models.Q(points__gte=1), name="question_points_gte_1"),
        ]

    def __str__(self):
        return self.text[:80]

    def refresh_hash(self, save=True):
        self.content_hash = compute_content_hash(self.text, [o.text for o in self.options.all()])
        if save:
            Question.objects.filter(pk=self.pk).update(content_hash=self.content_hash)
        return self.content_hash

    @property
    def correct_option_ids(self):
        return {o.id for o in self.options.all() if o.is_correct}


class AnswerOption(TimeStampedModel):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="options")
    text = models.CharField(max_length=1000)
    is_correct = models.BooleanField(default=False)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]
        indexes = [models.Index(fields=["question", "order"])]

    def __str__(self):
        return self.text[:60]
