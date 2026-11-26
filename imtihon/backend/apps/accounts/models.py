from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel
from apps.core.validators import validate_image_upload


class Role(models.TextChoices):
    STUDENT = "student", _("Student")
    CREATOR = "creator", _("Creator")
    ADMIN = "admin", _("Administrator")


class Language(models.TextChoices):
    UZ = "uz", "O'zbekcha"
    EN = "en", "English"
    RU = "ru", "Русский"
    TR = "tr", "Türkçe"
    AR = "ar", "العربية"
    FR = "fr", "Français"
    DE = "de", "Deutsch"


class Theme(models.TextChoices):
    MIDNIGHT = "midnight", "Midnight"
    LIGHT = "light", "Light"
    OLED = "oled", "OLED Black"
    CREAM = "cream", "Warm Cream"
    OCEAN = "ocean", "Ocean"
    FOREST = "forest", "Forest"
    LAVENDER = "lavender", "Lavender"


class ImtihonUserManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("role", Role.ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    """Login is by e-mail. ``role`` is the single source of truth for permissions."""

    email = models.EmailField(_("email address"), unique=True)
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.STUDENT, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username"]

    objects = ImtihonUserManager()

    class Meta:
        ordering = ["-date_joined"]
        indexes = [models.Index(fields=["role", "is_active"])]

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    @property
    def is_admin_role(self):
        return self.is_superuser or self.role == Role.ADMIN

    @property
    def is_creator_role(self):
        return self.is_admin_role or self.role == Role.CREATOR

    def __str__(self):
        return self.email


class UserProfile(TimeStampedModel):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    full_name = models.CharField(max_length=150, blank=True)
    bio = models.TextField(blank=True, max_length=1000)
    organization = models.CharField(max_length=150, blank=True)
    avatar = models.ImageField(upload_to="avatars/", blank=True, null=True, validators=[validate_image_upload])

    def __str__(self):
        return self.full_name or self.user.email


class UserPreference(TimeStampedModel):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="preferences")
    language = models.CharField(max_length=5, choices=Language.choices, default=Language.EN)
    theme = models.CharField(max_length=16, choices=Theme.choices, default=Theme.MIDNIGHT)
    email_notifications = models.BooleanField(default=True)
    sound_effects = models.BooleanField(default=True)

    def __str__(self):
        return f"Preferences({self.user_id})"
