"""Question business logic.

``clean_question_data`` is the single validation routine shared by the REST
editor, CSV/JSON importers and the AI assistant, so every entry path enforces
exactly the same rules.
"""
from django.db import transaction
from django.utils.translation import gettext as _

from apps.core.exceptions import DomainError

from .models import AnswerOption, Difficulty, Question, QuestionSource, QuestionType, compute_content_hash

MAX_OPTIONS = 10
TRUE_WORDS = {"true", "t", "yes", "y", "1", "rost", "to'g'ri", "togri", "ha", "верно", "правда", "да", "doğru", "dogru", "evet", "vrai", "oui", "wahr", "richtig", "ja", "صحيح", "نعم"}
FALSE_WORDS = {"false", "f", "no", "n", "0", "yolg'on", "yolgon", "noto'g'ri", "notogri", "yo'q", "неверно", "ложь", "нет", "yanlış", "yanlis", "hayır", "hayir", "faux", "non", "falsch", "nein", "خطأ", "لا"}

QUESTION_FIELDS = {
    "question_type", "text", "explanation", "difficulty", "points", "time_limit",
    "topic", "tags", "image_url", "category_id",
}


def _int_or_none(value):
    if value in (None, ""):
        return None
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        raise ValueError(value)


def clean_question_data(data):
    """Normalise and validate a question dict.

    Input: ``{"text", "question_type", "options": [{"text", "is_correct"}], ...}``
    Returns ``(clean_dict, errors)``. ``errors`` is a list of human readable strings.
    """
    errors = []
    clean = {}

    text = str(data.get("text") or "").strip()
    if not text:
        errors.append(_("Question text is required."))
    elif len(text) > 5000:
        errors.append(_("Question text is too long (max 5000 characters)."))
    clean["text"] = text

    qtype = str(data.get("question_type") or "").strip().lower().replace("-", "_").replace(" ", "_")
    qtype = {"single_choice": "single", "multiple_choice": "multiple", "multi": "multiple", "tf": "true_false",
             "truefalse": "true_false", "boolean": "true_false"}.get(qtype, qtype)

    raw_options = data.get("options") or []
    options = []
    for idx, opt in enumerate(raw_options):
        if isinstance(opt, str):
            opt = {"text": opt, "is_correct": False}
        opt_text = str(opt.get("text") or "").strip()
        if not opt_text:
            continue
        options.append({"id": opt.get("id"), "text": opt_text[:1000], "is_correct": bool(opt.get("is_correct")), "order": len(options)})

    if not qtype:
        if len(options) == 2 and all(o["text"].lower() in TRUE_WORDS | FALSE_WORDS for o in options):
            qtype = QuestionType.TRUE_FALSE
        elif sum(o["is_correct"] for o in options) > 1:
            qtype = QuestionType.MULTIPLE
        else:
            qtype = QuestionType.SINGLE
    if qtype not in QuestionType.values:
        errors.append(_("Unknown question type '%(t)s'.") % {"t": qtype})
        qtype = QuestionType.SINGLE
    clean["question_type"] = qtype

    if qtype == QuestionType.TRUE_FALSE and not options:
        correct = data.get("correct_bool")
        options = [
            {"id": None, "text": "True", "is_correct": correct is True, "order": 0},
            {"id": None, "text": "False", "is_correct": correct is False, "order": 1},
        ]

    seen = set()
    for opt in options:
        key = opt["text"].casefold()
        if key in seen:
            errors.append(_("Duplicate answer option '%(o)s'.") % {"o": opt["text"]})
        seen.add(key)

    correct_count = sum(1 for o in options if o["is_correct"])
    if len(options) < 2:
        errors.append(_("At least two answer options are required."))
    if len(options) > MAX_OPTIONS:
        errors.append(_("At most %(n)s answer options are allowed.") % {"n": MAX_OPTIONS})
    if qtype == QuestionType.TRUE_FALSE and len(options) != 2:
        errors.append(_("True/False questions must have exactly two options."))
    if correct_count == 0:
        errors.append(_("Mark at least one correct answer."))
    elif qtype in (QuestionType.SINGLE, QuestionType.TRUE_FALSE) and correct_count > 1:
        errors.append(_("Single-choice questions must have exactly one correct answer."))
    clean["options"] = options

    difficulty = str(data.get("difficulty") or "").strip().lower()
    difficulty = DIFFICULTY_ALIASES.get(difficulty, difficulty) or Difficulty.MEDIUM
    if difficulty not in Difficulty.values:
        errors.append(_("Unknown difficulty '%(d)s' (use easy, medium or hard).") % {"d": data.get("difficulty")})
        difficulty = Difficulty.MEDIUM
    clean["difficulty"] = difficulty

    try:
        points = _int_or_none(data.get("points"))
        clean["points"] = points if points is not None else 1
        if not 1 <= clean["points"] <= 1000:
            errors.append(_("Points must be between 1 and 1000."))
    except ValueError:
        errors.append(_("Points must be a whole number."))
        clean["points"] = 1

    try:
        tl = _int_or_none(data.get("time_limit"))
        if tl is not None and not 5 <= tl <= 3600:
            errors.append(_("Timer must be between 5 and 3600 seconds."))
        clean["time_limit"] = tl
    except ValueError:
        errors.append(_("Timer must be a number of seconds."))
        clean["time_limit"] = None

    clean["explanation"] = str(data.get("explanation") or "").strip()[:5000]
    clean["topic"] = str(data.get("topic") or "").strip()[:120]
    clean["image_url"] = str(data.get("image_url") or "").strip()[:1000]
    if clean["image_url"] and not clean["image_url"].lower().startswith(("http://", "https://")):
        errors.append(_("Image URL must start with http:// or https://."))
    tags = data.get("tags") or []
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.replace(";", ",").split(",")]
    clean["tags"] = [str(t)[:40] for t in tags if str(t).strip()][:20]
    if data.get("category_id"):
        clean["category_id"] = data.get("category_id")
    return clean, errors


DIFFICULTY_ALIASES = {
    "1": "easy", "e": "easy", "oson": "easy", "легко": "easy", "лёгкий": "easy", "легкий": "easy", "kolay": "easy",
    "facile": "easy", "leicht": "easy", "einfach": "easy", "سهل": "easy", "low": "easy", "beginner": "easy",
    "2": "medium", "m": "medium", "o'rta": "medium", "orta": "medium", "средний": "medium", "средне": "medium",
    "moyen": "medium", "mittel": "medium", "متوسط": "medium", "normal": "medium", "intermediate": "medium",
    "3": "hard", "h": "hard", "qiyin": "hard", "сложно": "hard", "сложный": "hard", "zor": "hard",
    "difficile": "hard", "schwer": "hard", "صعب": "hard", "high": "hard", "difficult": "hard", "advanced": "hard",
}


def _apply_options(question, options):
    existing = {o.id: o for o in question.options.all()}
    keep = set()
    for order, opt in enumerate(options):
        obj = existing.get(opt.get("id")) if opt.get("id") else None
        if obj is None:
            obj = AnswerOption(question=question)
        obj.text, obj.is_correct, obj.order = opt["text"], opt["is_correct"], order
        obj.save()
        keep.add(obj.id)
    AnswerOption.objects.filter(question=question).exclude(id__in=keep).delete()


def _assign_fields(question, clean):
    for field in QUESTION_FIELDS:
        if field in clean:
            setattr(question, field, clean[field])


@transaction.atomic
def create_question(owner, data, *, bank=None, source=QuestionSource.MANUAL, image=None):
    clean, errors = clean_question_data(data)
    if errors:
        raise DomainError(" ".join(errors), code="invalid_question")
    from apps.question_bank.models import QuestionBank

    question = Question(owner=owner, bank=bank or QuestionBank.default_for(owner), source=source)
    _assign_fields(question, clean)
    if image is not None:
        question.image = image
    question.content_hash = compute_content_hash(clean["text"], [o["text"] for o in clean["options"]])
    question.save()
    _apply_options(question, clean["options"])
    return question


@transaction.atomic
def update_question(question, data, *, image=None):
    merged = {
        "text": question.text, "question_type": question.question_type, "explanation": question.explanation,
        "difficulty": question.difficulty, "points": question.points, "time_limit": question.time_limit,
        "topic": question.topic, "tags": question.tags, "image_url": question.image_url,
        "options": [{"id": o.id, "text": o.text, "is_correct": o.is_correct} for o in question.options.all()],
    }
    merged.update({k: v for k, v in data.items() if v is not None or k == "time_limit"})
    clean, errors = clean_question_data(merged)
    if errors:
        raise DomainError(" ".join(errors), code="invalid_question")
    _assign_fields(question, clean)
    if "bank" in data and data["bank"] is not None:
        question.bank = data["bank"]
    if image is not None:
        question.image = image
    question.content_hash = compute_content_hash(clean["text"], [o["text"] for o in clean["options"]])
    question.save()
    _apply_options(question, clean["options"])
    return question


@transaction.atomic
def duplicate_question(question, owner=None):
    owner = owner or question.owner
    copy = Question.objects.create(
        owner=owner, bank=question.bank if question.owner_id == owner.id else None,
        question_type=question.question_type, text=question.text, image=question.image,
        image_url=question.image_url, explanation=question.explanation, difficulty=question.difficulty,
        points=question.points, time_limit=question.time_limit, topic=question.topic,
        category=question.category, tags=list(question.tags), source=QuestionSource.DUPLICATE,
        content_hash=question.content_hash,
    )
    AnswerOption.objects.bulk_create(
        [AnswerOption(question=copy, text=o.text, is_correct=o.is_correct, order=o.order) for o in question.options.all()]
    )
    return copy


def question_to_dict(question, *, include_answers=True):
    """Portable representation used by JSON export (and re-importable)."""
    data = {
        "text": question.text,
        "question_type": question.question_type,
        "options": [
            {"text": o.text, **({"is_correct": o.is_correct} if include_answers else {})}
            for o in question.options.all()
        ],
        "explanation": question.explanation if include_answers else "",
        "difficulty": question.difficulty,
        "points": question.points,
        "time_limit": question.time_limit,
        "topic": question.topic,
        "tags": question.tags,
        "image_url": question.image_url or (question.image.url if question.image else ""),
    }
    return data
