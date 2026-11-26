import logging

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.db import transaction
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from .models import User

logger = logging.getLogger(__name__)


@transaction.atomic
def register_user(*, email, username, password, role, full_name="", language=None):
    user = User.objects.create_user(username=username, email=email, password=password, role=role)
    if full_name:
        user.profile.full_name = full_name
        user.profile.save(update_fields=["full_name", "updated_at"])
    if language:
        user.preferences.language = language
        user.preferences.save(update_fields=["language", "updated_at"])
    return user


def build_password_reset_link(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    base = settings.FRONTEND_URL.rstrip("/")
    return f"{base}/reset-password?uid={uid}&token={token}", uid, token


def request_password_reset(email):
    """Behaves identically whether or not the e-mail exists (no account enumeration)."""
    user = User.objects.filter(email__iexact=email.strip(), is_active=True).first()
    if not user:
        return
    from .tasks import send_password_reset_email

    send_password_reset_email.delay(user.pk)


def blacklist_all_tokens(user):
    """Invalidate every refresh token of a user (password change/reset, deactivation)."""
    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)
