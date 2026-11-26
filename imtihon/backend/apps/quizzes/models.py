from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel
from apps.core.validators import validate_image_upload

MAX_PER_ATTEMPT = 20


class QuizCategory(TimeStampedModel):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    description = models.CharField(max_length=255, blank=True)
    icon = models.CharField(max_length=40, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "quiz categories"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name, allow_unicode=True)[:120] or "category"
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Visibility(models.TextChoices):
    PRIVATE = "private", _("Private")
    UNLISTED = "unlisted", _("Unlisted (link only)")
    PUBLIC = "public", _("Public")


class QuizStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    PUBLISHED = "published", _("Published")
    ARCHIVED = "archived", _("Archived")


class ModerationStatus(models.TextChoices):
    APPROVED = "approved", _("Approved")
    PENDING = "pending", _("Pending review")
    REJECTED = "rejected", _("Rejected")


class QuizQuerySet(models.QuerySet):
    @staticmethod
    def visibility_q(user, include_unlisted_id=None):
        public = Q(status=QuizStatus.PUBLISHED, visibility=Visibility.PUBLIC, moderation_status=ModerationStatus.APPROVED)
        cond = public
        if user and user.is_authenticated:
            assigned_ids = QuizAssignment.objects.filter(student=user).values("quiz_id")
            cond |= Q(owner=user) | Q(pk__in=assigned_ids, status=QuizStatus.PUBLISHED)
        if include_unlisted_id is not None:
            try:
                pk = int(include_unlisted_id)
            except (TypeError, ValueError):
                pk = None
            if pk is not None:
                cond |= Q(pk=pk, status=QuizStatus.PUBLISHED, visibility=Visibility.UNLISTED) & ~Q(
                    moderation_status=ModerationStatus.REJECTED)
        return cond

    def visible_to(self, user):
        """Quizzes a user may *see* (not necessarily edit)."""
        if user and user.is_authenticated and user.is_admin_role:
            return self.all()
        return self.filter(self.visibility_q(user))

    def playable_by(self, user, include_unlisted_id=None):
        if user and user.is_authenticated and user.is_admin_role:
            return self.all()
        return self.filter(self.visibility_q(user, include_unlisted_id))


class Quiz(TimeStampedModel):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="quizzes")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, max_length=5000)
    category = models.ForeignKey(QuizCategory, null=True, blank=True, on_delete=models.SET_NULL, related_name="quizzes")
    cover_image = models.ImageField(upload_to="quiz_covers/", null=True, blank=True, validators=[validate_image_upload])
    visibility = models.CharField(max_length=10, choices=Visibility.choices, default=Visibility.PRIVATE)
    status = models.CharField(max_length=10, choices=QuizStatus.choices, default=QuizStatus.DRAFT)
    moderation_status = models.CharField(
        max_length=10, choices=ModerationStatus.choices, default=ModerationStatus.APPROVED
    )
    moderation_note = models.CharField(max_length=500, blank=True)
    language = models.CharField(max_length=5, blank=True)
    default_question_time = models.PositiveIntegerField(
        default=30, validators=[MinValueValidator(5), MaxValueValidator(3600)]
    )
    questions_per_attempt = models.PositiveSmallIntegerField(
        default=10, validators=[MinValueValidator(1), MaxValueValidator(MAX_PER_ATTEMPT)]
    )
    shuffle_questions = models.BooleanField(default=True)
    shuffle_options = models.BooleanField(default=True)
    show_answers_after = models.BooleanField(default=True)
    pass_percentage = models.PositiveSmallIntegerField(default=60, validators=[MaxValueValidator(100)])
    published_at = models.DateTimeField(null=True, blank=True)
    tags = models.JSONField(default=list, blank=True)

    objects = QuizQuerySet.as_manager()

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["status", "visibility", "moderation_status"]),
            models.Index(fields=["owner", "-updated_at"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(questions_per_attempt__gte=1) & Q(questions_per_attempt__lte=MAX_PER_ATTEMPT),
                name="quiz_questions_per_attempt_1_20",
            ),
            models.CheckConstraint(condition=Q(pass_percentage__lte=100), name="quiz_pass_percentage_lte_100"),
        ]

    def __str__(self):
        return self.title


class QuizQuestion(TimeStampedModel):
    """Places a reusable bank question into a quiz (optionally inside a round)."""

    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="quiz_questions")
    question = models.ForeignKey("questions.Question", on_delete=models.CASCADE, related_name="quiz_links")
    round = models.ForeignKey("rounds.QuizRound", null=True, blank=True, on_delete=models.SET_NULL, related_name="quiz_questions")
    order = models.PositiveIntegerField(default=0)
    points_override = models.PositiveSmallIntegerField(null=True, blank=True)
    time_limit_override = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["round__order", "order", "id"]
        constraints = [models.UniqueConstraint(fields=["quiz", "question"], name="uniq_quiz_question")]
        indexes = [models.Index(fields=["quiz", "order"])]

    @property
    def effective_points(self):
        return self.points_override or self.question.points

    @property
    def effective_time_limit(self):
        return self.time_limit_override or self.question.time_limit or self.quiz.default_question_time


class QuizAssignment(TimeStampedModel):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="assignments")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="assigned_quizzes")
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="assignments_made"
    )
    due_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["quiz", "student"], name="uniq_quiz_assignment")]
