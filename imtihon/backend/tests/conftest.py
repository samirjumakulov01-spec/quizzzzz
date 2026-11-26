import itertools

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.questions.services import create_question
from apps.quizzes.models import Quiz, QuizStatus, Visibility
from apps.quizzes.services import attach_questions_to_quiz

PASSWORD = "Str0ng-Test-Pass!"
_counter = itertools.count()


@pytest.fixture(autouse=True)
def _clear_cache(settings):
    cache.clear()  # reset throttling between tests
    settings.CELERY_TASK_ALWAYS_EAGER = True
    yield
    cache.clear()


def make_user(role=Role.STUDENT, **kw):
    n = next(_counter)
    return User.objects.create_user(
        username=kw.pop("username", f"user{n}"), email=kw.pop("email", f"user{n}@example.com"),
        password=PASSWORD, role=role, **kw,
    )


@pytest.fixture
def student(db):
    return make_user(Role.STUDENT)


@pytest.fixture
def creator(db):
    return make_user(Role.CREATOR)


@pytest.fixture
def admin_user(db):
    return make_user(Role.ADMIN)


def client_for(user=None):
    client = APIClient()
    if user is not None:
        client.force_authenticate(user)
    return client


@pytest.fixture
def api():
    return client_for


def q_data(i=0, n_options=4, correct=0, **extra):
    return {
        "text": f"Question number {i}?",
        "options": [{"text": f"Answer {i}-{j}", "is_correct": j == correct} for j in range(n_options)],
        **extra,
    }


def make_quiz(owner, n_questions=5, *, published=True, visibility=Visibility.PUBLIC, per_attempt=10, **kw):
    quiz = Quiz.objects.create(
        owner=owner, title=kw.pop("title", "Test quiz"), questions_per_attempt=per_attempt,
        status=QuizStatus.PUBLISHED if published else QuizStatus.DRAFT, visibility=visibility,
        shuffle_questions=kw.pop("shuffle_questions", False), shuffle_options=kw.pop("shuffle_options", False), **kw,
    )
    questions = [create_question(owner, q_data(i)) for i in range(n_questions)]
    attach_questions_to_quiz(quiz, questions)
    return quiz
