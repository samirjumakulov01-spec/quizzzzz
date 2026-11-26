"""Solo attempt workflow with server-side enforcement.

Rules enforced here (never trusted from the client):
* an attempt holds at most ``MAX_QUESTIONS_PER_ATTEMPT`` (20) questions;
* questions are served one at a time and each has a server deadline;
* answers after the deadline (+ small network grace) earn 0 points;
* correct answers are never returned while the attempt is in progress.
"""
import random
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.exceptions import DomainError
from apps.quizzes.models import Quiz, QuizStatus

from .models import AttemptMode, AttemptQuestion, AttemptStatus, QuizAttempt, UserAnswer


def max_questions():
    return settings.IMTIHON["MAX_QUESTIONS_PER_ATTEMPT"]


def grace():
    return timedelta(seconds=settings.IMTIHON["ANSWER_GRACE_SECONDS"])


def _check_count(requested):
    limit = max_questions()
    if requested is None:
        return None
    try:
        requested = int(requested)
    except (TypeError, ValueError):
        raise DomainError(_("Question count must be a number."))
    if requested < 1 or requested > limit:
        raise DomainError(
            _("An attempt can contain between 1 and %(n)s questions.") % {"n": limit}, code="question_limit"
        )
    return requested


def get_playable_quiz(user, quiz_id):
    quiz = Quiz.objects.playable_by(user, include_unlisted_id=quiz_id).filter(pk=quiz_id).first()
    if quiz is None:
        raise DomainError(_("Quiz not found."), code="not_found", status_code=404)
    if quiz.status != QuizStatus.PUBLISHED and quiz.owner_id != user.id and not user.is_admin_role:
        raise DomainError(_("This quiz is not published."), code="not_published", status_code=403)
    return quiz


def select_questions(quiz, count, *, round_id=None, shuffle=None):
    links = list(quiz.quiz_questions.select_related("question").prefetch_related("question__options"))
    if round_id:
        links = [l for l in links if l.round_id == int(round_id)]
    if not links:
        raise DomainError(_("This quiz has no questions yet."), code="empty_quiz")
    count = min(count, len(links), max_questions())
    shuffle = quiz.shuffle_questions if shuffle is None else shuffle
    return random.sample(links, count) if shuffle else links[:count]


def build_attempt_questions(attempt, links, *, shuffle_options):
    items = []
    for order, link in enumerate(links):
        option_ids = [o.id for o in link.question.options.all()]
        if shuffle_options and link.question.question_type != "true_false":
            random.shuffle(option_ids)
        items.append(
            AttemptQuestion(
                attempt=attempt, question=link.question, order=order, option_order=option_ids,
                points=link.effective_points, time_limit=link.effective_time_limit,
            )
        )
    if len(items) > max_questions():  # defensive, DB constraint also enforces this
        raise DomainError(_("Too many questions for one attempt."), code="question_limit")
    AttemptQuestion.objects.bulk_create(items)
    return items


@transaction.atomic
def start_attempt(user, quiz_id, *, question_count=None, round_id=None):
    requested = _check_count(question_count)
    quiz = get_playable_quiz(user, quiz_id)
    count = requested or quiz.questions_per_attempt
    links = select_questions(quiz, count, round_id=round_id)

    # only one open solo attempt per quiz: close older ones
    for old in QuizAttempt.objects.select_for_update().filter(
        user=user, quiz=quiz, mode=AttemptMode.SOLO, status=AttemptStatus.IN_PROGRESS
    ):
        finish_attempt(old, status=AttemptStatus.ABANDONED)

    now = timezone.now()
    total_seconds = sum(l.effective_time_limit for l in links) + settings.IMTIHON["ANSWER_GRACE_SECONDS"] * len(links)
    attempt = QuizAttempt.objects.create(
        user=user, quiz=quiz, mode=AttemptMode.SOLO, question_count=len(links), started_at=now,
        expires_at=now + timedelta(seconds=total_seconds + 60),
        max_score=sum(l.effective_points for l in links),
    )
    build_attempt_questions(attempt, links, shuffle_options=quiz.shuffle_options)
    return attempt


def _lock(attempt):
    return QuizAttempt.objects.select_for_update().get(pk=attempt.pk)


def _record_timeout(aq):
    UserAnswer.objects.get_or_create(
        attempt_id=aq.attempt_id, attempt_question=aq,
        defaults={"is_skipped": True, "is_late": True, "points_awarded": 0, "is_correct": False,
                  "time_taken_ms": aq.time_limit * 1000},
    )


@transaction.atomic
def current_question(attempt):
    """Return the AttemptQuestion currently being answered (serving it if needed),
    or ``None`` when the attempt is over. Expired questions are closed."""
    attempt = _lock(attempt)
    if not attempt.is_open:
        return attempt, None
    now = timezone.now()
    if now > attempt.expires_at:
        finish_attempt(attempt, status=AttemptStatus.EXPIRED)
        return attempt, None
    while True:
        aq = (
            attempt.attempt_questions.filter(answer__isnull=True)
            .select_related("question").prefetch_related("question__options").order_by("order").first()
        )
        if aq is None:
            finish_attempt(attempt)
            return attempt, None
        if aq.served_at is None:
            aq.served_at = now
            aq.deadline = now + timedelta(seconds=aq.time_limit)
            aq.save(update_fields=["served_at", "deadline", "updated_at"])
            attempt.current_index = aq.order
            attempt.save(update_fields=["current_index", "updated_at"])
            return attempt, aq
        if now > aq.deadline + grace():
            _record_timeout(aq)
            continue
        return attempt, aq


def score_answer(aq, selected_ids):
    correct = {o.id for o in aq.question.options.all() if o.is_correct}
    is_correct = bool(selected_ids) and set(selected_ids) == correct
    return is_correct, (aq.points if is_correct else 0)


@transaction.atomic
def submit_answer(attempt, attempt_question_id, option_ids, *, skip=False):
    attempt = _lock(attempt)
    if not attempt.is_open:
        raise DomainError(_("This attempt is already finished."), code="attempt_closed")
    aq = (
        attempt.attempt_questions.select_related("question").prefetch_related("question__options")
        .filter(pk=attempt_question_id).first()
    )
    if aq is None:
        raise DomainError(_("Question is not part of this attempt."), code="not_found", status_code=404)
    if hasattr(aq, "answer"):
        raise DomainError(_("This question was already answered."), code="already_answered", status_code=409)
    if aq.served_at is None:
        raise DomainError(_("This question has not been served yet."), code="not_served")

    option_ids = list(dict.fromkeys(int(i) for i in (option_ids or [])))
    valid_ids = {o.id for o in aq.question.options.all()}
    if set(option_ids) - valid_ids:
        raise DomainError(_("Invalid answer option."), code="invalid_option")
    if aq.question.question_type in ("single", "true_false") and len(option_ids) > 1:
        raise DomainError(_("Select only one answer."), code="invalid_option")

    now = timezone.now()
    late = now > aq.deadline + grace()
    if skip or not option_ids:
        is_correct, points = False, 0
    else:
        is_correct, points = score_answer(aq, option_ids)
    if late:
        is_correct, points = False, 0

    answer = UserAnswer.objects.create(
        attempt=attempt, attempt_question=aq, is_correct=is_correct, points_awarded=points, is_late=late,
        is_skipped=skip or not option_ids, answered_at=now,
        time_taken_ms=max(0, int((now - aq.served_at).total_seconds() * 1000)),
    )
    if option_ids and not late:
        answer.selected_options.set(option_ids)
    attempt.score += points
    attempt.save(update_fields=["score", "updated_at"])
    return attempt, answer


@transaction.atomic
def finish_attempt(attempt, status=AttemptStatus.COMPLETED):
    from apps.results.services import create_result

    attempt = _lock(attempt)
    if not attempt.is_open:
        return attempt
    attempt.status = status
    attempt.completed_at = timezone.now()
    attempt.score = sum(attempt.answers.values_list("points_awarded", flat=True))
    attempt.save(update_fields=["status", "completed_at", "score", "updated_at"])
    if status != AttemptStatus.ABANDONED:
        create_result(attempt)
    return attempt


def expire_stale():
    now = timezone.now()
    count = 0
    for attempt in QuizAttempt.objects.filter(status=AttemptStatus.IN_PROGRESS, expires_at__lt=now, mode=AttemptMode.SOLO):
        finish_attempt(attempt, status=AttemptStatus.EXPIRED)
        count += 1
    return count
