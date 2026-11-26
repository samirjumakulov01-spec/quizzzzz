from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.attempts import services
from apps.attempts.models import AttemptQuestion, QuizAttempt
from apps.core.exceptions import DomainError
from apps.results.models import QuizResult

from .conftest import make_quiz

pytestmark = pytest.mark.django_db


def start(client, quiz, **kw):
    return client.post("/api/attempts/", {"quiz": quiz.id, **kw}, format="json")


# ------------------------------------------------------------------ 20 question rule
def test_attempt_never_exceeds_20_questions(api, creator, student):
    quiz = make_quiz(creator, 50, per_attempt=20)
    c = api(student)
    assert start(c, quiz, question_count=21).status_code == 400
    assert start(c, quiz, question_count=1000).status_code == 400
    assert start(c, quiz, question_count=0).status_code == 400
    ok = start(c, quiz, question_count=20)
    assert ok.status_code == 201 and ok.data["question_count"] == 20
    assert AttemptQuestion.objects.filter(attempt_id=ok.data["id"]).count() == 20
    default = start(c, quiz)
    assert default.data["question_count"] == 20


def test_question_count_capped_by_pool(api, creator, student):
    quiz = make_quiz(creator, 3)
    resp = start(api(student), quiz, question_count=15)
    assert resp.status_code == 201 and resp.data["question_count"] == 3


def test_service_layer_rejects_over_limit_even_without_api(creator, student):
    quiz = make_quiz(creator, 30)
    with pytest.raises(DomainError):
        services.start_attempt(student, quiz.id, question_count=25)


def test_database_constraint_blocks_over_limit(creator, student):
    quiz = make_quiz(creator, 1)
    with pytest.raises(IntegrityError), transaction.atomic():
        QuizAttempt.objects.create(user=student, quiz=quiz, question_count=21, expires_at=timezone.now())


def test_multiplayer_room_limit(api, creator):
    quiz = make_quiz(creator, 40)
    c = api(creator)
    assert c.post("/api/multiplayer/rooms/", {"quiz": quiz.id, "question_count": 21}, format="json").status_code == 400
    ok = c.post("/api/multiplayer/rooms/", {"quiz": quiz.id, "question_count": 20}, format="json")
    assert ok.status_code == 201 and ok.data["question_count"] == 20


# ------------------------------------------------------------------ solo workflow
def test_full_solo_flow_scoring_and_no_answer_leak(api, creator, student):
    quiz = make_quiz(creator, 4, per_attempt=4)  # option 0 is correct in every question
    c = api(student)
    attempt_id = start(c, quiz).data["id"]
    answered = 0
    while True:
        cur = c.get(f"/api/attempts/{attempt_id}/current/").data
        if cur["finished"]:
            break
        q = cur["question"]
        assert "is_correct" not in str(q) and "explanation" not in q  # nothing leaks
        assert q["remaining_seconds"] > 0
        # review is blocked while in progress
        assert c.get(f"/api/attempts/{attempt_id}/review/").status_code == 403
        correct_text = q["text"].replace("Question number ", "").rstrip("?")
        target = next(o for o in q["options"] if o["text"] == f"Answer {correct_text}-0")
        choice = target["id"] if answered % 2 == 0 else next(o["id"] for o in q["options"] if o["id"] != target["id"])
        resp = c.post(f"/api/attempts/{attempt_id}/answer/", {"attempt_question": q["attempt_question"], "option_ids": [choice]}, format="json")
        assert resp.status_code == 200 and "is_correct" not in resp.data
        # cannot answer twice
        again = c.post(f"/api/attempts/{attempt_id}/answer/", {"attempt_question": q["attempt_question"], "option_ids": [choice]}, format="json")
        assert again.status_code == 409
        answered += 1
    result = QuizResult.objects.get(attempt_id=attempt_id)
    assert (result.correct_count, result.incorrect_count, result.unanswered_count) == (2, 2, 0)
    assert float(result.percentage) == 50.0 and result.total_questions == 4
    review = c.get(f"/api/attempts/{attempt_id}/review/").data
    assert len(review["items"]) == 4 and any(o["is_correct"] for o in review["items"][0]["options"])


def test_cannot_answer_unserved_question(api, creator, student):
    quiz = make_quiz(creator, 3)
    c = api(student)
    attempt_id = start(c, quiz).data["id"]
    future = AttemptQuestion.objects.filter(attempt_id=attempt_id).order_by("-order").first()
    resp = c.post(f"/api/attempts/{attempt_id}/answer/", {"attempt_question": future.id, "option_ids": []}, format="json")
    assert resp.status_code == 400 and resp.data["code"] == "not_served"


def test_invalid_option_rejected(api, creator, student):
    quiz = make_quiz(creator, 2)
    other = make_quiz(creator, 1)
    foreign_option = other.quiz_questions.first().question.options.first().id
    c = api(student)
    attempt_id = start(c, quiz).data["id"]
    q = c.get(f"/api/attempts/{attempt_id}/current/").data["question"]
    resp = c.post(f"/api/attempts/{attempt_id}/answer/", {"attempt_question": q["attempt_question"], "option_ids": [foreign_option]}, format="json")
    assert resp.status_code == 400


def test_late_answer_earns_zero_points(api, creator, student):
    quiz = make_quiz(creator, 1)
    c = api(student)
    attempt_id = start(c, quiz).data["id"]
    q = c.get(f"/api/attempts/{attempt_id}/current/").data["question"]
    # simulate the clock passing the server deadline
    AttemptQuestion.objects.filter(pk=q["attempt_question"]).update(deadline=timezone.now() - timedelta(seconds=30))
    correct = AttemptQuestion.objects.get(pk=q["attempt_question"]).question.options.get(is_correct=True).id
    resp = c.post(f"/api/attempts/{attempt_id}/answer/", {"attempt_question": q["attempt_question"], "option_ids": [correct]}, format="json")
    assert resp.status_code == 200 and resp.data["is_late"]
    assert resp.data["attempt"]["score"] == 0


def test_expired_question_auto_skipped(api, creator, student):
    quiz = make_quiz(creator, 2)
    c = api(student)
    attempt_id = start(c, quiz).data["id"]
    first = c.get(f"/api/attempts/{attempt_id}/current/").data["question"]
    AttemptQuestion.objects.filter(pk=first["attempt_question"]).update(deadline=timezone.now() - timedelta(minutes=1))
    nxt = c.get(f"/api/attempts/{attempt_id}/current/").data["question"]
    assert nxt["attempt_question"] != first["attempt_question"] and nxt["index"] == 1


def test_finish_early_counts_unanswered(api, creator, student):
    quiz = make_quiz(creator, 5, per_attempt=5)
    c = api(student)
    attempt_id = start(c, quiz).data["id"]
    c.get(f"/api/attempts/{attempt_id}/current/")
    assert c.post(f"/api/attempts/{attempt_id}/finish/").data["status"] == "completed"
    result = QuizResult.objects.get(attempt_id=attempt_id)
    assert result.unanswered_count == 5 and float(result.percentage) == 0


def test_draft_quiz_not_playable_by_students_but_owner_can_preview(api, creator, student):
    quiz = make_quiz(creator, 2, published=False)
    assert start(api(student), quiz).status_code == 404
    assert start(api(creator), quiz).status_code == 201


def test_results_analytics_endpoints(api, creator, student):
    quiz = make_quiz(creator, 2)
    c = api(student)
    attempt_id = start(c, quiz).data["id"]
    c.post(f"/api/attempts/{attempt_id}/finish/")
    summary = c.get("/api/results/summary/").data
    assert summary["total_results"] == 1 and summary["completion_rate"] == 100.0
    assert "series" in c.get("/api/results/progress/").data
    stats = api(creator).get(f"/api/results/quiz/{quiz.id}/stats/").data
    assert stats["results"] == 1 and len(stats["questions"]) == 2
    assert stats["participants_results"][0]["email"] == student.email
    achievements = c.get("/api/results/achievements/").data
    assert any(a["code"] == "first-steps" and a["earned"] for a in achievements)
    for role_url, user in [("/api/dashboard/student/", student), ("/api/dashboard/creator/", creator)]:
        assert api(user).get(role_url).status_code == 200
    assert api(student).get("/api/dashboard/creator/").status_code == 403
