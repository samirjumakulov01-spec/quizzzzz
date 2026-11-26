import re

import pytest
from django.core import mail
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.administration.models import PlatformSetting

from .conftest import PASSWORD, make_user

pytestmark = pytest.mark.django_db


def register(client, **kw):
    data = {"email": "new@example.com", "username": "newbie", "password": PASSWORD, **kw}
    return client.post("/api/auth/register/", data, format="json")


def test_register_returns_tokens_and_creates_profile():
    resp = register(APIClient(), full_name="New Person", language="uz")
    assert resp.status_code == 201, resp.data
    assert resp.data["access"] and resp.data["refresh"]
    user = User.objects.get(email="new@example.com")
    assert user.role == "student"
    assert user.profile.full_name == "New Person"
    assert user.preferences.language == "uz"
    assert user.password != PASSWORD and user.check_password(PASSWORD)  # hashed


def test_register_cannot_create_admin():
    resp = register(APIClient(), role="admin")
    assert resp.status_code == 400
    assert not User.objects.filter(email="new@example.com").exists()


def test_register_creator_respects_platform_setting():
    PlatformSetting.objects.create(key="allow_creator_signup", value={"value": False})
    assert register(APIClient(), role="creator").status_code == 400
    PlatformSetting.objects.filter(key="allow_creator_signup").update(value={"value": True})
    assert register(APIClient(), role="creator").status_code == 201


def test_register_rejects_weak_password_and_duplicate_email():
    assert register(APIClient(), password="12345678").status_code == 400
    make_user(email="dup@example.com")
    assert register(APIClient(), email="DUP@example.com").status_code == 400


def test_login_refresh_logout_flow():
    make_user(email="login@example.com")
    client = APIClient()
    bad = client.post("/api/auth/login/", {"email": "login@example.com", "password": "wrong"}, format="json")
    assert bad.status_code == 401
    resp = client.post("/api/auth/login/", {"email": "LOGIN@example.com", "password": PASSWORD}, format="json")
    assert resp.status_code == 200
    access, refresh = resp.data["access"], resp.data["refresh"]
    assert resp.data["user"]["email"] == "login@example.com"

    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    assert client.get("/api/auth/me/").status_code == 200

    new = client.post("/api/auth/refresh/", {"refresh": refresh}, format="json")
    assert new.status_code == 200
    refresh = new.data["refresh"]  # rotated

    assert client.post("/api/auth/logout/", {"refresh": refresh}, format="json").status_code == 205
    # the logged-out refresh token is invalid now
    assert client.post("/api/auth/refresh/", {"refresh": refresh}, format="json").status_code == 401


def test_me_update_cannot_change_role(api, student):
    client = api(student)
    resp = client.patch("/api/auth/me/", {"full_name": "Changed", "role": "admin"}, format="json")
    assert resp.status_code == 200
    student.refresh_from_db()
    assert student.role == "student"
    assert student.profile.full_name == "Changed"


def test_preferences_saved(api, student):
    client = api(student)
    resp = client.patch("/api/auth/me/preferences/", {"language": "ar", "theme": "ocean"}, format="json")
    assert resp.status_code == 200
    student.preferences.refresh_from_db()
    assert (student.preferences.language, student.preferences.theme) == ("ar", "ocean")
    assert client.patch("/api/auth/me/preferences/", {"theme": "neon"}, format="json").status_code == 400


def test_password_reset_flow(settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    make_user(email="reset@example.com")
    client = APIClient()
    assert client.post("/api/auth/password-reset/", {"email": "reset@example.com"}, format="json").status_code == 200
    assert client.post("/api/auth/password-reset/", {"email": "nobody@example.com"}, format="json").status_code == 200
    assert len(mail.outbox) == 1
    uid, token = re.search(r"uid=([^&\s]+)&token=([^\s]+)", mail.outbox[0].body).groups()
    resp = client.post("/api/auth/password-reset/confirm/",
                       {"uid": uid, "token": token, "new_password": "An0ther-Strong-Pass"}, format="json")
    assert resp.status_code == 200
    login = client.post("/api/auth/login/", {"email": "reset@example.com", "password": "An0ther-Strong-Pass"}, format="json")
    assert login.status_code == 200
    # token is single use
    again = client.post("/api/auth/password-reset/confirm/",
                        {"uid": uid, "token": token, "new_password": "Third-Strong-Pass1"}, format="json")
    assert again.status_code == 400


def test_password_change_requires_old_password(api, student):
    client = api(student)
    assert client.post("/api/auth/me/password/", {"old_password": "x", "new_password": "N3w-Strong-Pass"},
                       format="json").status_code == 400
    assert client.post("/api/auth/me/password/", {"old_password": PASSWORD, "new_password": "N3w-Strong-Pass"},
                       format="json").status_code == 200
