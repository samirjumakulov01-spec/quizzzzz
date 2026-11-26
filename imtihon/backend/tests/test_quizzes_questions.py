import json

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.questions.models import Question
from apps.quizzes.models import Quiz

from .conftest import make_quiz, q_data

pytestmark = pytest.mark.django_db


# ------------------------------------------------------------------ questions
def test_create_question_validates_rules(api, creator):
    c = api(creator)
    ok = c.post("/api/questions/", q_data(difficulty="hard", time_limit=45, points=3, tags=["a", "b"]), format="json")
    assert ok.status_code == 201, ok.data
    assert ok.data["difficulty"] == "hard" and ok.data["points"] == 3 and len(ok.data["options"]) == 4

    no_correct = q_data(correct=99)
    assert c.post("/api/questions/", no_correct, format="json").status_code == 400
    two_correct_single = q_data()
    two_correct_single["options"][1]["is_correct"] = True
    two_correct_single["question_type"] = "single"
    assert c.post("/api/questions/", two_correct_single, format="json").status_code == 400
    two_correct_single["question_type"] = "multiple"
    assert c.post("/api/questions/", two_correct_single, format="json").status_code == 201
    one_option = q_data(n_options=1)
    assert c.post("/api/questions/", one_option, format="json").status_code == 400
    assert c.post("/api/questions/", q_data(time_limit=1), format="json").status_code == 400


def test_true_false_question(api, creator):
    resp = api(creator).post("/api/questions/", {
        "text": "The sky is blue.", "question_type": "true_false",
        "options": [{"text": "True", "is_correct": True}, {"text": "False", "is_correct": False}],
    }, format="json")
    assert resp.status_code == 201
    assert resp.data["question_type"] == "true_false"


def test_update_duplicate_delete_question(api, creator):
    c = api(creator)
    q = c.post("/api/questions/", q_data(), format="json").data
    opts = q["options"]
    opts[0]["is_correct"], opts[2]["is_correct"] = False, True
    opts[1]["text"] = "Edited option"
    upd = c.patch(f"/api/questions/{q['id']}/", {"text": "Edited?", "options": opts[:3]}, format="json")
    assert upd.status_code == 200, upd.data
    assert [o["text"] for o in upd.data["options"]][1] == "Edited option"
    assert len(upd.data["options"]) == 3 and upd.data["options"][2]["is_correct"]

    dup = c.post(f"/api/questions/{q['id']}/duplicate/")
    assert dup.status_code == 201 and dup.data["id"] != q["id"] and dup.data["text"] == "Edited?"
    assert c.delete(f"/api/questions/{q['id']}/").status_code == 204
    assert Question.objects.filter(owner=creator).count() == 1


def test_question_bank_is_unlimited_and_paginated(api, creator):
    from apps.questions.services import create_question

    for i in range(130):
        create_question(creator, q_data(i, topic="Algebra" if i % 2 else "Geometry", difficulty="easy" if i % 3 else "hard"))
    c = api(creator)
    page = c.get("/api/questions/?page_size=50")
    assert page.data["count"] == 130 and len(page.data["results"]) == 50 and page.data["next"]
    assert c.get("/api/questions/?topic=Algebra").data["count"] == 65
    assert c.get("/api/questions/?difficulty=hard").data["count"] == 44
    assert c.get("/api/questions/?search=number 12").data["count"] >= 1
    topics = {t["topic"]: t["count"] for t in c.get("/api/questions/topics/").data}
    assert topics == {"Algebra": 65, "Geometry": 65}


def test_collections_and_banks(api, creator):
    c = api(creator)
    ids = [c.post("/api/questions/", q_data(i), format="json").data["id"] for i in range(3)]
    col = c.post("/api/question-bank/collections/", {"name": "Midterm"}, format="json").data
    assert c.post(f"/api/question-bank/collections/{col['id']}/add-questions/", {"question_ids": ids[:2]},
                  format="json").data["question_count"] == 2
    assert c.get(f"/api/questions/?collection={col['id']}").data["count"] == 2
    bank = c.post("/api/question-bank/banks/", {"name": "Physics"}, format="json")
    assert bank.status_code == 201
    banks = c.get("/api/question-bank/banks/").data
    assert any(b["is_default"] for b in banks)
    default = next(b for b in banks if b["is_default"])
    assert c.delete(f"/api/question-bank/banks/{default['id']}/").status_code == 400


# ------------------------------------------------------------------ quizzes
def test_quiz_create_publish_requires_questions(api, creator):
    c = api(creator)
    quiz = c.post("/api/quizzes/", {"title": "Draft quiz", "questions_per_attempt": 10}, format="json")
    assert quiz.status_code == 201 and quiz.data["status"] == "draft"
    qid = quiz.data["id"]
    assert c.post(f"/api/quizzes/{qid}/publish/").status_code == 400
    q = c.post("/api/questions/", q_data(), format="json").data["id"]
    assert c.post(f"/api/quizzes/{qid}/add-questions/", {"question_ids": [q]}, format="json").data["added"] == 1
    pub = c.post(f"/api/quizzes/{qid}/publish/")
    assert pub.status_code == 200 and pub.data["status"] == "published"


def test_quiz_questions_per_attempt_limited_to_20(api, creator):
    c = api(creator)
    assert c.post("/api/quizzes/", {"title": "x", "questions_per_attempt": 21}, format="json").status_code == 400
    assert c.post("/api/quizzes/", {"title": "x", "questions_per_attempt": 20}, format="json").status_code == 201


def test_rounds_reorder_and_move(api, creator):
    c = api(creator)
    quiz = make_quiz(creator, 4)
    r1 = c.post("/api/rounds/", {"quiz": quiz.id, "title": "Round A"}, format="json").data
    r2 = c.post("/api/rounds/", {"quiz": quiz.id, "title": "Round B"}, format="json").data
    assert r2["order"] > r1["order"]
    links = c.get(f"/api/quizzes/{quiz.id}/questions/").data
    move = c.post(f"/api/quizzes/{quiz.id}/move-question/", {"link_id": links[0]["id"], "round": r2["id"]}, format="json")
    assert move.status_code == 200 and move.data["round"] == r2["id"]
    new_order = [l["id"] for l in reversed(links)]
    assert c.post(f"/api/quizzes/{quiz.id}/reorder/", {"ids": new_order}, format="json").status_code == 200
    assert c.post("/api/rounds/reorder/", {"quiz": quiz.id, "ids": [r2["id"], r1["id"]]}, format="json").status_code == 200
    rounds = c.get(f"/api/rounds/?quiz={quiz.id}").data
    assert [r["id"] for r in rounds] == [r2["id"], r1["id"]]
    # a round of another quiz cannot be used
    other = make_quiz(creator, 1)
    r_other = c.post("/api/rounds/", {"quiz": other.id, "title": "X"}, format="json").data
    bad = c.post(f"/api/quizzes/{quiz.id}/move-question/", {"link_id": links[1]["id"], "round": r_other["id"]}, format="json")
    assert bad.status_code == 404


def test_duplicate_quiz(api, creator):
    quiz = make_quiz(creator, 3)
    resp = api(creator).post(f"/api/quizzes/{quiz.id}/duplicate/")
    assert resp.status_code == 201
    copy = Quiz.objects.get(pk=resp.data["id"])
    assert copy.status == "draft" and copy.quiz_questions.count() == 3


def test_quiz_json_export_import_roundtrip(api, creator):
    c = api(creator)
    quiz = make_quiz(creator, 3, title="Roundtrip", description="desc", per_attempt=7)
    rnd = c.post("/api/rounds/", {"quiz": quiz.id, "title": "Final"}, format="json").data
    link = c.get(f"/api/quizzes/{quiz.id}/questions/").data[0]
    c.post(f"/api/quizzes/{quiz.id}/move-question/", {"link_id": link["id"], "round": rnd["id"]}, format="json")
    exported = c.get(f"/api/quizzes/{quiz.id}/export/")
    assert exported.status_code == 200
    payload = json.loads(exported.content)
    assert payload["format"] == "imtihon.questions" and len(payload["questions"]) == 3
    assert payload["quiz"]["questions_per_attempt"] == 7
    assert any(q.get("round") == "Final" for q in payload["questions"])

    upload = SimpleUploadedFile("quiz.json", exported.content, content_type="application/json")
    imported = c.post("/api/quizzes/import-json/", {"file": upload}, format="multipart")
    assert imported.status_code == 201, imported.data
    new_quiz = Quiz.objects.get(pk=imported.data["quiz"]["id"])
    assert new_quiz.title == "Roundtrip" and new_quiz.questions_per_attempt == 7
    assert new_quiz.quiz_questions.count() == 3
    assert new_quiz.rounds.filter(title="Final").exists()
    assert new_quiz.quiz_questions.filter(round__title="Final").count() == 1
    # every field preserved
    orig = sorted((q["text"], json.dumps(q["options"], sort_keys=True), q["difficulty"], q["points"]) for q in payload["questions"])
    again = json.loads(c.get(f"/api/quizzes/{new_quiz.id}/export/").content)
    new = sorted((q["text"], json.dumps(q["options"], sort_keys=True), q["difficulty"], q["points"]) for q in again["questions"])
    assert orig == new


def test_question_bank_export_csv_and_json(api, creator):
    c = api(creator)
    for i in range(3):
        c.post("/api/questions/", q_data(i, explanation="why"), format="json")
    as_json = c.get("/api/question-bank/export/?type=json")
    assert len(json.loads(as_json.content)["questions"]) == 3
    as_csv = c.get("/api/question-bank/export/?type=csv")
    assert as_csv.status_code == 200 and as_csv.content.decode("utf-8-sig").startswith("question,type,option_a")


def test_assignments_notify_student(api, creator, student):
    quiz = make_quiz(creator)
    resp = api(creator).post(f"/api/quizzes/{quiz.id}/assignments/",
                             {"emails": [student.email, "ghost@example.com"]}, format="json")
    assert resp.status_code == 201 and resp.data["assigned"] == 1 and resp.data["unknown_emails"] == ["ghost@example.com"]
    assert api(student).get("/api/my-assignments/").data["count"] == 1
    assert api(student).get("/api/notifications/unread-count/").data["count"] == 1
