import pytest
from rest_framework.test import APIClient

from apps.quizzes.models import Visibility

from .conftest import make_quiz, make_user, q_data

pytestmark = pytest.mark.django_db

ADMIN_ENDPOINTS = ["/api/admin/users/", "/api/admin/quizzes/", "/api/admin/activity-logs/", "/api/admin/settings/",
                   "/api/admin/reports/", "/api/dashboard/admin/"]


def test_anonymous_is_rejected():
    client = APIClient()
    for url in ["/api/quizzes/", "/api/questions/", "/api/attempts/", "/api/auth/me/"] + ADMIN_ENDPOINTS:
        assert client.get(url).status_code == 401, url


@pytest.mark.parametrize("url", ADMIN_ENDPOINTS)
def test_admin_endpoints_forbidden_for_students_and_creators(api, student, creator, url):
    assert api(student).get(url).status_code == 403
    assert api(creator).get(url).status_code == 403


@pytest.mark.parametrize("url", ADMIN_ENDPOINTS)
def test_admin_endpoints_allowed_for_admin(api, admin_user, url):
    assert api(admin_user).get(url).status_code == 200


def test_forged_role_claim_is_ignored(student):
    """A token whose payload says role=admin must not grant admin access."""
    from rest_framework_simplejwt.tokens import AccessToken

    token = AccessToken.for_user(student)
    token["role"] = "admin"
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert client.get("/api/admin/users/").status_code == 403


def test_tampered_token_rejected(student):
    from rest_framework_simplejwt.tokens import AccessToken

    token = str(AccessToken.for_user(student))
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token[:-4]}abcd")
    assert client.get("/api/auth/me/").status_code == 401


def test_student_cannot_create_quiz_or_questions(api, student):
    client = api(student)
    assert client.post("/api/quizzes/", {"title": "x"}, format="json").status_code == 403
    assert client.post("/api/questions/", q_data(), format="json").status_code == 403


def test_creator_cannot_modify_others_quiz(api, creator):
    other = make_user("creator")
    quiz = make_quiz(other)
    client = api(creator)
    assert client.patch(f"/api/quizzes/{quiz.id}/", {"title": "hacked"}, format="json").status_code == 403
    assert client.delete(f"/api/quizzes/{quiz.id}/").status_code == 403
    assert client.post(f"/api/quizzes/{quiz.id}/publish/").status_code == 403
    assert client.get(f"/api/quizzes/{quiz.id}/questions/").status_code == 403  # answers hidden
    assert client.get(f"/api/results/quiz/{quiz.id}/stats/").status_code == 404


def test_private_quiz_hidden_from_others(api, creator, student):
    private = make_quiz(creator, visibility=Visibility.PRIVATE, title="secret")
    public = make_quiz(creator, title="open")
    ids = {q["id"] for q in api(student).get("/api/quizzes/").data["results"]}
    assert public.id in ids and private.id not in ids
    assert api(student).get(f"/api/quizzes/{private.id}/").status_code == 404
    assert api(student).post("/api/attempts/", {"quiz": private.id}, format="json").status_code == 404


def test_unlisted_quiz_reachable_by_link_only(api, creator, student):
    unlisted = make_quiz(creator, visibility=Visibility.UNLISTED)
    ids = {q["id"] for q in api(student).get("/api/quizzes/").data["results"]}
    assert unlisted.id not in ids
    assert api(student).get(f"/api/quizzes/{unlisted.id}/").status_code == 200
    assert api(student).post("/api/attempts/", {"quiz": unlisted.id}, format="json").status_code == 201


def test_questions_are_private_to_owner(api, creator):
    other = make_user("creator")
    resp = api(other).post("/api/questions/", q_data(), format="json")
    qid = resp.data["id"]
    client = api(creator)
    assert client.get(f"/api/questions/{qid}/").status_code == 404
    assert client.patch(f"/api/questions/{qid}/", {"text": "x"}, format="json").status_code == 404
    assert client.delete(f"/api/questions/{qid}/").status_code == 404
    assert qid not in [q["id"] for q in client.get("/api/questions/").data["results"]]


def test_cannot_add_foreign_questions_to_own_quiz(api, creator):
    other = make_user("creator")
    foreign = api(other).post("/api/questions/", q_data(), format="json").data["id"]
    quiz = api(creator).post("/api/quizzes/", {"title": "Mine"}, format="json").data["id"]
    resp = api(creator).post(f"/api/quizzes/{quiz}/add-questions/", {"question_ids": [foreign]}, format="json")
    assert resp.status_code == 400


def test_attempts_and_results_are_private(api, creator, student):
    quiz = make_quiz(creator)
    attempt = api(student).post("/api/attempts/", {"quiz": quiz.id}, format="json").data["id"]
    intruder = make_user()
    assert api(intruder).get(f"/api/attempts/{attempt}/").status_code == 404
    assert api(intruder).get(f"/api/attempts/{attempt}/current/").status_code == 404
    assert api(intruder).post(f"/api/attempts/{attempt}/finish/").status_code == 404


def test_admin_cannot_demote_self_and_can_change_roles(api, admin_user, student):
    client = api(admin_user)
    assert client.patch(f"/api/admin/users/{admin_user.id}/", {"role": "student"}, format="json").status_code == 400
    assert client.patch(f"/api/admin/users/{student.id}/", {"role": "creator"}, format="json").status_code == 200
    student.refresh_from_db()
    assert student.role == "creator"


def test_categories_read_all_write_admin(api, student, admin_user):
    assert api(student).get("/api/categories/").status_code == 200
    assert api(student).post("/api/categories/", {"name": "X"}, format="json").status_code == 403
    assert api(admin_user).post("/api/categories/", {"name": "X"}, format="json").status_code == 201
