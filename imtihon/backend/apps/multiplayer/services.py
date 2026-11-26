"""Multiplayer room state machine. All state lives in the database; the
WebSocket consumer only relays events. Every action re-checks permissions."""
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.attempts import services as attempt_services
from apps.attempts.models import AttemptMode, AttemptQuestion, AttemptStatus, QuizAttempt
from apps.core.exceptions import DomainError
from apps.quizzes.models import QuizQuestion

from .models import MultiplayerParticipant, MultiplayerRoom, RoomStatus, generate_room_code


def _code():
    for _attempt in range(20):
        code = generate_room_code()
        if not MultiplayerRoom.objects.filter(code=code).exists():
            return code
    raise DomainError(_("Could not allocate a room code, try again."))


@transaction.atomic
def create_room(host, quiz_id, *, question_count=None, max_participants=50, host_plays=False):
    quiz = attempt_services.get_playable_quiz(host, quiz_id)
    count = attempt_services._check_count(question_count) or quiz.questions_per_attempt
    links = attempt_services.select_questions(quiz, count)
    room = MultiplayerRoom.objects.create(
        code=_code(), host=host, quiz=quiz, question_count=len(links), question_ids=[l.id for l in links],
        max_participants=max(2, min(int(max_participants or 50), 200)), host_plays=host_plays,
    )
    if host_plays:
        join_room(host, room.code, nickname=host.username)
    return room


def get_room_for_member(user, code):
    room = MultiplayerRoom.objects.select_related("quiz", "host").filter(code=str(code).upper()).first()
    if room is None:
        raise DomainError(_("Room not found."), code="not_found", status_code=404)
    if room.host_id == user.id or user.is_admin_role:
        return room, None
    participant = room.participants.filter(user=user, is_kicked=False).first()
    if participant is None:
        raise DomainError(_("You are not a member of this room."), code="not_member", status_code=403)
    return room, participant


@transaction.atomic
def join_room(user, code, *, nickname=None):
    room = MultiplayerRoom.objects.select_for_update().filter(code=str(code).strip().upper()).first()
    if room is None:
        raise DomainError(_("Room not found."), code="not_found", status_code=404)
    existing = room.participants.filter(user=user).first()
    if existing:
        if existing.is_kicked:
            raise DomainError(_("You were removed from this room."), code="kicked", status_code=403)
        return room, existing
    if room.status != RoomStatus.LOBBY:
        raise DomainError(_("The game has already started."), code="started", status_code=409)
    if room.participants.filter(is_kicked=False).count() >= room.max_participants:
        raise DomainError(_("The room is full."), code="full", status_code=409)
    nickname = (nickname or user.username or "player").strip()[:40] or "player"
    base, n = nickname, 1
    while room.participants.filter(nickname=nickname).exists():
        n += 1
        nickname = f"{base[:36]}#{n}"
    try:
        participant = MultiplayerParticipant.objects.create(room=room, user=user, nickname=nickname)
    except IntegrityError:
        raise DomainError(_("Could not join, try again."))
    return room, participant


def require_host(room, user):
    if room.host_id != user.id and not user.is_admin_role:
        raise DomainError(_("Only the host can do this."), code="not_host", status_code=403)


@transaction.atomic
def kick(room, user, participant_id):
    require_host(room, user)
    updated = room.participants.filter(pk=participant_id).exclude(user=room.host).update(is_kicked=True, is_connected=False)
    if not updated:
        raise DomainError(_("Participant not found."), status_code=404)


@transaction.atomic
def start_game(room, user):
    room = MultiplayerRoom.objects.select_for_update().get(pk=room.pk)
    require_host(room, user)
    if room.status != RoomStatus.LOBBY:
        raise DomainError(_("The game has already started."), code="started", status_code=409)
    participants = list(room.participants.filter(is_kicked=False).select_related("user"))
    if not participants:
        raise DomainError(_("At least one participant must join first."), code="no_participants")
    links = {l.id: l for l in QuizQuestion.objects.filter(pk__in=room.question_ids).select_related("question", "quiz")
             .prefetch_related("question__options")}
    ordered = [links[i] for i in room.question_ids if i in links]
    if not ordered:
        raise DomainError(_("This quiz has no questions."), code="empty_quiz")
    now = timezone.now()
    total = sum(l.effective_time_limit for l in ordered)
    for p in participants:
        attempt = QuizAttempt.objects.create(
            user=p.user, quiz=room.quiz, mode=AttemptMode.MULTIPLAYER, room=room, question_count=len(ordered),
            started_at=now, expires_at=now + timedelta(hours=3, seconds=total),
            max_score=sum(l.effective_points for l in ordered),
        )
        # same order and same option order for everyone in the room
        attempt_services.build_attempt_questions(attempt, ordered, shuffle_options=False)
        p.attempt = attempt
        p.save(update_fields=["attempt", "updated_at"])
    room.status = RoomStatus.LOBBY
    room.started_at = now
    room.question_count = len(ordered)
    room.save(update_fields=["status", "started_at", "question_count", "updated_at"])
    return next_question(room, user)


@transaction.atomic
def next_question(room, user):
    room = MultiplayerRoom.objects.select_for_update().get(pk=room.pk)
    require_host(room, user)
    if room.status in (RoomStatus.FINISHED, RoomStatus.CANCELLED):
        raise DomainError(_("The game is over."), code="finished", status_code=409)
    if room.status == RoomStatus.QUESTION:
        raise DomainError(_("Finish the current question first."), code="in_question", status_code=409)
    index = room.current_index + 1
    if index >= room.question_count:
        return finish_game(room, user)
    now = timezone.now()
    sample = AttemptQuestion.objects.filter(attempt__room=room, order=index).first()
    if sample is None:
        raise DomainError(_("Game has not been started."), code="not_started", status_code=409)
    deadline = now + timedelta(seconds=sample.time_limit)
    AttemptQuestion.objects.filter(attempt__room=room, order=index).update(served_at=now, deadline=deadline)
    QuizAttempt.objects.filter(room=room).update(current_index=index)
    room.current_index = index
    room.status = RoomStatus.QUESTION
    room.question_started_at = now
    room.question_deadline = deadline
    room.save(update_fields=["current_index", "status", "question_started_at", "question_deadline", "updated_at"])
    return room


def question_payload(room):
    aq = (AttemptQuestion.objects.filter(attempt__room=room, order=room.current_index)
          .select_related("question").prefetch_related("question__options").first())
    if aq is None:
        return None
    q = aq.question
    options = {o.id: o for o in q.options.all()}
    order = [i for i in aq.option_order if i in options]
    return {
        "index": room.current_index, "total": room.question_count, "text": q.text, "question_type": q.question_type,
        "image": (q.image.url if q.image else q.image_url) or None, "points": aq.points, "time_limit": aq.time_limit,
        "deadline": room.question_deadline.isoformat() if room.question_deadline else None,
        "server_time": timezone.now().isoformat(),
        "options": [{"id": options[i].id, "text": options[i].text} for i in order],
    }


@transaction.atomic
def submit(room, user, option_ids):
    room = MultiplayerRoom.objects.select_for_update().get(pk=room.pk)
    if room.status != RoomStatus.QUESTION:
        raise DomainError(_("No question is open."), code="closed", status_code=409)
    participant = room.participants.filter(user=user, is_kicked=False).select_related("attempt").first()
    if participant is None or participant.attempt is None:
        raise DomainError(_("You are not playing in this room."), code="not_member", status_code=403)
    aq = participant.attempt.attempt_questions.filter(order=room.current_index).first()
    attempt, answer = attempt_services.submit_answer(participant.attempt, aq.id, option_ids)
    if answer.is_correct:
        elapsed = (answer.answered_at - aq.served_at).total_seconds() if aq.served_at else aq.time_limit
        speed = max(0.0, 1 - elapsed / max(aq.time_limit, 1))
        bonus = int(round(answer.points_awarded * 1000 * (0.5 + 0.5 * speed)))
        participant.score += bonus
        participant.correct_count += 1
        participant.save(update_fields=["score", "correct_count", "updated_at"])
    answered = AttemptQuestion.objects.filter(attempt__room=room, order=room.current_index, answer__isnull=False).count()
    total = room.participants.filter(is_kicked=False, attempt__isnull=False).count()
    return answer, answered, total


@transaction.atomic
def end_question(room, *, user=None, force=False):
    """Close the open question (host action or deadline reached). Idempotent."""
    room = MultiplayerRoom.objects.select_for_update().get(pk=room.pk)
    if user is not None:
        require_host(room, user)
    if room.status != RoomStatus.QUESTION:
        return room, None
    if not force and user is None and room.question_deadline and timezone.now() < room.question_deadline:
        return room, None
    for aq in AttemptQuestion.objects.filter(attempt__room=room, order=room.current_index, answer__isnull=True):
        attempt_services._record_timeout(aq)
    room.status = RoomStatus.REVEAL
    room.save(update_fields=["status", "updated_at"])
    aq = (AttemptQuestion.objects.filter(attempt__room=room, order=room.current_index)
          .select_related("question").prefetch_related("question__options").first())
    reveal = {
        "index": room.current_index,
        "correct_option_ids": [o.id for o in aq.question.options.all() if o.is_correct] if aq else [],
        "explanation": aq.question.explanation if aq else "",
        "leaderboard": leaderboard(room),
    }
    return room, reveal


@transaction.atomic
def finish_game(room, user=None):
    room = MultiplayerRoom.objects.select_for_update().get(pk=room.pk)
    if user is not None:
        require_host(room, user)
    if room.status == RoomStatus.FINISHED:
        return room
    room.status = RoomStatus.FINISHED
    room.finished_at = timezone.now()
    room.save(update_fields=["status", "finished_at", "updated_at"])
    for attempt in QuizAttempt.objects.filter(room=room, status=AttemptStatus.IN_PROGRESS):
        attempt_services.finish_attempt(attempt)
    winner = room.participants.filter(is_kicked=False, attempt__isnull=False).order_by("-score", "created_at").first()
    if winner and winner.score > 0:
        from apps.results.services import award_achievements

        award_achievements(winner.user, multiplayer_win=True)
    return room


def leaderboard(room):
    return [
        {"participant_id": p.id, "user_id": p.user_id, "nickname": p.nickname, "score": p.score,
         "correct": p.correct_count, "connected": p.is_connected}
        for p in room.participants.filter(is_kicked=False).order_by("-score", "created_at")
    ]


def room_state(room, *, for_user=None):
    data = {
        "code": room.code, "status": room.status, "quiz": {"id": room.quiz_id, "title": room.quiz.title},
        "host": {"id": room.host_id, "username": room.host.username}, "question_count": room.question_count,
        "current_index": room.current_index, "max_participants": room.max_participants,
        "question_deadline": room.question_deadline.isoformat() if room.question_deadline else None,
        "server_time": timezone.now().isoformat(), "participants": leaderboard(room),
    }
    if for_user is not None:
        data["is_host"] = room.host_id == for_user.id
        me = room.participants.filter(user=for_user).first()
        data["me"] = {"participant_id": me.id, "nickname": me.nickname} if me else None
    if room.status == RoomStatus.QUESTION:
        data["question"] = question_payload(room)
        if for_user is not None:
            data["answered"] = AttemptQuestion.objects.filter(
                attempt__room=room, attempt__user=for_user, order=room.current_index, answer__isnull=False
            ).exists()
    return data
