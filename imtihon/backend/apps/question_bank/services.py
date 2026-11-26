import csv
import io

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.exceptions import DomainError
from apps.questions.models import Question, QuestionSource, compute_content_hash
from apps.questions.services import clean_question_data, create_question, question_to_dict

from .models import QuestionBank

EXPORT_FORMAT = "imtihon.questions"
EXPORT_VERSION = 1


def commit_import(owner, rows, *, bank=None, quiz=None, round_obj=None, skip_duplicates=True, source=QuestionSource.CSV):
    """Save validated rows. Each row is saved in its own savepoint so one bad
    row never rolls back the others (partial successful import)."""
    from apps.quizzes.services import attach_questions_to_quiz
    from apps.rounds.models import QuizRound

    bank = bank or QuestionBank.default_for(owner)
    existing = set(Question.objects.filter(owner=owner).values_list("content_hash", flat=True)) if skip_duplicates else set()
    created, failed, skipped = [], [], []
    round_cache = {}

    for index, row in enumerate(rows, start=1):
        row_no = row.get("row", index) if isinstance(row, dict) else index
        data = row.get("data", row) if isinstance(row, dict) else {}
        clean, errors = clean_question_data(data)
        if errors:
            failed.append({"row": row_no, "errors": errors, "data": data})
            continue
        content_hash = compute_content_hash(clean["text"], [o["text"] for o in clean["options"]])
        if skip_duplicates and content_hash in existing:
            skipped.append({"row": row_no, "reason": _("Duplicate question skipped.")})
            continue
        try:
            with transaction.atomic():
                question = create_question(owner, clean, bank=bank, source=source)
                target_round = round_obj
                round_title = str(data.get("round") or "").strip()
                if quiz is not None and round_title and target_round is None:
                    if round_title not in round_cache:
                        rnd = QuizRound.objects.filter(quiz=quiz, title=round_title).first()
                        if rnd is None:
                            rnd = QuizRound.objects.create(quiz=quiz, title=round_title, order=quiz.rounds.count())
                        round_cache[round_title] = rnd
                    target_round = round_cache[round_title]
                if quiz is not None:
                    attach_questions_to_quiz(quiz, [question], round_obj=target_round)
        except (DomainError, IntegrityError) as exc:
            failed.append({"row": row_no, "errors": [str(getattr(exc, "message", exc))], "data": data})
            continue
        existing.add(content_hash)
        created.append({"row": row_no, "id": question.id})
    return {"created": created, "failed": failed, "skipped": skipped,
            "summary": {"created": len(created), "failed": len(failed), "skipped": len(skipped)}}


def export_questions_json(questions, *, quiz=None):
    payload = {
        "format": EXPORT_FORMAT,
        "version": EXPORT_VERSION,
        "exported_at": timezone.now().isoformat(),
        "questions": [],
    }
    if quiz is not None:
        payload["quiz"] = {
            "title": quiz.title, "description": quiz.description,
            "category": quiz.category.name if quiz.category else None,
            "visibility": quiz.visibility, "default_question_time": quiz.default_question_time,
            "questions_per_attempt": quiz.questions_per_attempt, "shuffle_questions": quiz.shuffle_questions,
            "shuffle_options": quiz.shuffle_options, "pass_percentage": quiz.pass_percentage,
            "show_answers_after": quiz.show_answers_after, "tags": quiz.tags,
        }
        payload["rounds"] = [
            {"title": r.title, "description": r.description, "order": r.order, "time_limit": r.time_limit}
            for r in quiz.rounds.all()
        ]
        links = quiz.quiz_questions.select_related("question", "round").prefetch_related("question__options")
        for link in links:
            item = question_to_dict(link.question)
            if link.round_id:
                item["round"] = link.round.title
            if link.points_override:
                item["points"] = link.points_override
            if link.time_limit_override:
                item["time_limit"] = link.time_limit_override
            payload["questions"].append(item)
    else:
        payload["questions"] = [question_to_dict(q) for q in questions]
    return payload


CSV_HEADER = ["question", "type"] + [f"option_{c}" for c in "abcdefghij"] + [
    "correct", "explanation", "difficulty", "time_limit", "points", "topic", "tags",
]


def export_questions_csv(questions):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(CSV_HEADER)
    for q in questions:
        opts = list(q.options.all())
        letters = ",".join("abcdefghij"[i].upper() for i, o in enumerate(opts) if o.is_correct)
        writer.writerow(
            [q.text, q.question_type] + [o.text for o in opts] + [""] * (10 - len(opts)) +
            [letters, q.explanation, q.difficulty, q.time_limit or "", q.points, q.topic, ",".join(q.tags)]
        )
    return "﻿" + buffer.getvalue()  # BOM so Excel opens UTF-8 correctly
