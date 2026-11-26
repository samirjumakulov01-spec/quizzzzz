from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.exceptions import DomainError

from .models import ModerationStatus, Quiz, QuizQuestion, QuizStatus, Visibility


def _next_order(quiz):
    return (quiz.quiz_questions.aggregate(m=Max("order"))["m"] or 0) + 1


@transaction.atomic
def attach_questions_to_quiz(quiz, questions, *, round_obj=None):
    """Add bank questions to a quiz (no limit on quiz size; attempts sample <= 20)."""
    if round_obj is not None and round_obj.quiz_id != quiz.id:
        raise DomainError(_("Round does not belong to this quiz."))
    existing = set(quiz.quiz_questions.values_list("question_id", flat=True))
    order = _next_order(quiz)
    links = []
    for q in questions:
        if q.id in existing:
            continue
        links.append(QuizQuestion(quiz=quiz, question=q, round=round_obj, order=order))
        existing.add(q.id)
        order += 1
    QuizQuestion.objects.bulk_create(links)
    Quiz.objects.filter(pk=quiz.pk).update(updated_at=timezone.now())
    return len(links)


@transaction.atomic
def reorder_quiz_questions(quiz, ordered_link_ids):
    links = {l.id: l for l in quiz.quiz_questions.select_for_update()}
    if set(ordered_link_ids) - set(links):
        raise DomainError(_("Unknown question in ordering."))
    for position, link_id in enumerate(ordered_link_ids, start=1):
        links[link_id].order = position
    QuizQuestion.objects.bulk_update([links[i] for i in ordered_link_ids], ["order"])


@transaction.atomic
def move_question(quiz, link_id, round_obj, position=None):
    link = quiz.quiz_questions.select_for_update().filter(pk=link_id).first()
    if link is None:
        raise DomainError(_("Question is not in this quiz."), status_code=404)
    if round_obj is not None and round_obj.quiz_id != quiz.id:
        raise DomainError(_("Round does not belong to this quiz."))
    link.round = round_obj
    if position is not None:
        link.order = position
    link.save(update_fields=["round", "order", "updated_at"])
    return link


def validate_publishable(quiz):
    problems = []
    if not quiz.title.strip():
        problems.append(_("Title is required."))
    count = quiz.quiz_questions.count()
    if count == 0:
        problems.append(_("Add at least one question before publishing."))
    return problems


@transaction.atomic
def publish_quiz(quiz, user):
    from apps.administration.models import get_setting

    problems = validate_publishable(quiz)
    if problems:
        raise DomainError(" ".join(problems), code="not_publishable")
    quiz.status = QuizStatus.PUBLISHED
    quiz.published_at = quiz.published_at or timezone.now()
    needs_review = quiz.visibility == Visibility.PUBLIC and get_setting("require_quiz_moderation") and not user.is_admin_role
    quiz.moderation_status = ModerationStatus.PENDING if needs_review else ModerationStatus.APPROVED
    quiz.save(update_fields=["status", "published_at", "moderation_status", "updated_at"])
    return quiz


@transaction.atomic
def duplicate_quiz(quiz, user):
    copy = Quiz.objects.create(
        owner=user, title=f"{quiz.title} (copy)"[:200], description=quiz.description, category=quiz.category,
        visibility=Visibility.PRIVATE, status=QuizStatus.DRAFT, language=quiz.language,
        default_question_time=quiz.default_question_time, questions_per_attempt=quiz.questions_per_attempt,
        shuffle_questions=quiz.shuffle_questions, shuffle_options=quiz.shuffle_options,
        show_answers_after=quiz.show_answers_after, pass_percentage=quiz.pass_percentage, tags=list(quiz.tags),
        cover_image=quiz.cover_image,
    )
    round_map = {}
    for rnd in quiz.rounds.all():
        old_id = rnd.id
        rnd.pk = None
        rnd.id = None
        rnd.quiz = copy
        rnd.save()
        round_map[old_id] = rnd
    links = quiz.quiz_questions.select_related("question").prefetch_related("question__options")
    if quiz.owner_id == user.id:
        new_links = [
            QuizQuestion(quiz=copy, question=l.question, round=round_map.get(l.round_id), order=l.order,
                         points_override=l.points_override, time_limit_override=l.time_limit_override)
            for l in links
        ]
    else:
        # copying someone else's (admin action / public template): copy questions too
        from apps.questions.services import duplicate_question

        new_links = [
            QuizQuestion(quiz=copy, question=duplicate_question(l.question, user), round=round_map.get(l.round_id),
                         order=l.order, points_override=l.points_override, time_limit_override=l.time_limit_override)
            for l in links
        ]
    QuizQuestion.objects.bulk_create(new_links)
    return copy


@transaction.atomic
def import_quiz_json(user, report, *, quiz=None):
    """Create (or extend) a quiz from a parsed JSON export: settings, rounds and questions."""
    from apps.question_bank.services import commit_import
    from apps.rounds.models import QuizRound

    from .models import QuizCategory

    if quiz is None:
        meta = report.quiz or {}
        category = None
        if meta.get("category"):
            category = QuizCategory.objects.filter(name__iexact=str(meta["category"])).first()
        quiz = Quiz.objects.create(
            owner=user,
            title=str(meta.get("title") or _("Imported quiz"))[:200],
            description=str(meta.get("description") or "")[:5000],
            category=category,
            default_question_time=_bounded(meta.get("default_question_time"), 5, 3600, 30),
            questions_per_attempt=_bounded(meta.get("questions_per_attempt"), 1, 20, 10),
            shuffle_questions=bool(meta.get("shuffle_questions", True)),
            shuffle_options=bool(meta.get("shuffle_options", True)),
            show_answers_after=bool(meta.get("show_answers_after", True)),
            pass_percentage=_bounded(meta.get("pass_percentage"), 0, 100, 60),
            tags=[str(t)[:40] for t in (meta.get("tags") or [])][:20],
        )
    for i, r in enumerate(report.rounds or []):
        if isinstance(r, dict) and r.get("title") and not quiz.rounds.filter(title=r["title"]).exists():
            QuizRound.objects.create(
                quiz=quiz, title=str(r["title"])[:150], description=str(r.get("description") or "")[:500],
                order=_bounded(r.get("order"), 0, 10000, i), time_limit=r.get("time_limit") or None,
            )
    rows = [{"row": r.row, "data": r.data} for r in report.rows if r.status != "invalid"]
    result = commit_import(user, rows, quiz=quiz, skip_duplicates=False, source="json")
    result["failed"] += [{"row": r.row, "errors": r.errors, "data": r.data} for r in report.rows if r.status == "invalid"]
    result["summary"]["failed"] = len(result["failed"])
    return quiz, result


def _bounded(value, lo, hi, default):
    try:
        return max(lo, min(hi, int(value)))
    except (TypeError, ValueError):
        return default
