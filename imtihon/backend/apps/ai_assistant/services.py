"""AI assistant use-cases. Every result is passed through the same validator as
manual questions and returned for MANUAL EDITING - nothing is saved here."""
import random
import re

from django.utils.translation import gettext as _

from apps.questions.services import clean_question_data

from .providers import AIProviderError, HeuristicProvider, configuration_status, get_provider

LANG_NAMES = {"uz": "Uzbek (Latin)", "en": "English", "ru": "Russian", "tr": "Turkish", "ar": "Arabic",
              "fr": "French", "de": "German"}
STOPWORDS = set("""a an the and or but of to in on at for with by from as is are was were be been this that these those it its
into than then there their they them he she his her we our you your i not no yes va bu u ular bilan uchun ham yoki и в на с по
что это как для не или от до ve bir bu ile için de da et le la les des un une du est sont der die das und ist ein eine mit""".split())


def estimate_time_limit(text, options=()):
    words = len(str(text).split()) + sum(len(str(o).split()) for o in options)
    seconds = 10 + words * 0.6
    return int(max(10, min(120, round(seconds / 5) * 5)))


def estimate_difficulty(text, options=()):
    words = len(str(text).split())
    score = words / 12 + len(options) * 0.3
    if re.search(r"\b(why|explain|compare|evaluate|nega|почему|neden|pourquoi|warum)\b", str(text), re.I):
        score += 1
    return "easy" if score < 2 else "hard" if score > 4 else "medium"


def review_heuristics(q):
    notes = []
    text = str(q.get("text") or "")
    opts = [str(o.get("text") or "") for o in q.get("options") or []]
    low = text.lower()
    if re.search(r"\bnot\b.*\bnot\b|\bemas\b.*\bemas\b|\bне\b.*\bне\b", low):
        notes.append(_("Double negative - the question may be confusing."))
    if re.search(r"\b(always|never|all|none|har doim|hech qachon|всегда|никогда)\b", low):
        notes.append(_("Absolute wording (always/never) can make the question ambiguous."))
    if any(re.search(r"all of the above|none of the above|barchasi|hech biri|все перечисленные", o.lower()) for o in opts):
        notes.append(_("Avoid 'all/none of the above' options."))
    norm = [re.sub(r"\W+", "", o.lower()) for o in opts]
    if len(set(norm)) < len(norm):
        notes.append(_("Two options are (almost) identical."))
    correct = [o for o in q.get("options") or [] if o.get("is_correct")]
    if q.get("question_type") in ("single", "true_false") and len(correct) != 1:
        notes.append(_("Single-choice question should have exactly one correct answer."))
    if opts and max(len(o) for o in opts) > 3 * (sum(len(o) for o in opts) / len(opts)) and len(opts) > 2:
        notes.append(_("One option is much longer than the others and may give the answer away."))
    if len(text) < 12:
        notes.append(_("Question text is very short; add context."))
    return notes


def _finalize(raw_questions, *, topic=""):
    results = []
    for raw in raw_questions:
        if not isinstance(raw, dict):
            continue
        raw.setdefault("topic", topic)
        clean, errors = clean_question_data(raw)
        opts = [o["text"] for o in clean["options"]]
        if not clean.get("time_limit"):
            clean["time_limit"] = estimate_time_limit(clean["text"], opts)
        notes = list(raw.get("review_notes") or []) + review_heuristics(clean)
        results.append({"question": clean, "errors": errors, "review_notes": list(dict.fromkeys(notes))})
    return results


def _instruction(task, *, count, language, difficulty=None, question_type=None, extra=""):
    parts = [task, f"Number of questions: {count}.", f"Language: {LANG_NAMES.get(language, 'English')}."]
    if difficulty:
        parts.append(f"Target difficulty: {difficulty}.")
    if question_type:
        parts.append(f"Question type: {question_type} (single = one correct; multiple = several correct; true_false = two options True/False).")
    else:
        parts.append("Use single-choice questions with 4 options unless the content suits true/false.")
    if extra:
        parts.append(extra)
    return "\n".join(parts)


def generate(*, topic="", source_text="", count=5, language="en", difficulty=None, question_type=None):
    count = max(1, min(int(count), 20))
    provider = get_provider()
    status = configuration_status()
    if provider.is_fallback:
        questions, note = _heuristic_generate(topic=topic, text=source_text, count=count, question_type=question_type)
        return {"provider": "heuristic", "configured": False, "message": status["message"], "notice": note,
                "items": _finalize(questions, topic=topic)}
    if source_text:
        task = ("Write quiz questions that can be answered ONLY from the following text. Do not use outside facts.\n"
                f"<text>\n{source_text[:20000]}\n</text>")
    else:
        task = f"Write quiz questions about this topic: {topic}"
    raw = provider.complete_questions(
        _instruction(task, count=count, language=language, difficulty=difficulty, question_type=question_type)
    )
    return {"provider": provider.name, "configured": True, "message": status["message"], "notice": "",
            "items": _finalize(raw[:count], topic=topic)}


def suggest(question, *, language="en", fields=("options", "correct", "explanation", "difficulty", "time_limit")):
    """Complete a partially written question (answer options, correct answer,
    explanation, difficulty, timer)."""
    provider = get_provider()
    text = str(question.get("text") or "").strip()
    if not text:
        raise AIProviderError(_("Write the question text first."))
    opts = [o.get("text") if isinstance(o, dict) else str(o) for o in question.get("options") or []]
    if provider.is_fallback:
        q = dict(question)
        if q.get("question_type") == "true_false" and not opts:
            q["options"] = [{"text": "True", "is_correct": False}, {"text": "False", "is_correct": False}]
        q["difficulty"] = estimate_difficulty(text, opts)
        q["time_limit"] = estimate_time_limit(text, opts)
        item = _finalize([q])[0]
        return {"provider": "heuristic", "configured": False, "message": configuration_status()["message"],
                "notice": _("Offline mode: difficulty and timer were estimated; options, correct answer and "
                            "explanation need an AI provider."), **item}
    existing = "\n".join(f"- {o}" for o in opts if o) or "(none yet)"
    task = (f"Improve and complete this quiz question. Keep the author's intent and wording where possible. "
            f"Fill in: {', '.join(fields)}.\nQuestion: {text}\nExisting options:\n{existing}")
    raw = provider.complete_questions(_instruction(task, count=1, language=language,
                                                   question_type=question.get("question_type")))
    item = _finalize(raw[:1])[0] if raw else {"question": question, "errors": [_("No suggestion returned.")], "review_notes": []}
    return {"provider": provider.name, "configured": True, "message": "", "notice": "", **item}


def review(questions, *, language="en"):
    """Flag ambiguous or problematic questions. Heuristics always run; the AI adds deeper notes."""
    questions = questions[:20]
    base = [{"index": i, "review_notes": review_heuristics(clean_question_data(q)[0])} for i, q in enumerate(questions)]
    provider = get_provider()
    if provider.is_fallback or not questions:
        return {"provider": "heuristic", "configured": False, "message": configuration_status()["message"], "items": base}
    listing = "\n\n".join(
        f"[{i}] {q.get('text')}\n" + "\n".join(
            f"  {'*' if o.get('is_correct') else '-'} {o.get('text')}" for o in q.get("options") or [])
        for i, q in enumerate(questions)
    )
    task = ("Review these quiz questions (* marks the author's correct answers). Return each question in the same "
            "order, corrected only if clearly wrong, and put every ambiguity, factual doubt, wrong key or wording "
            f"problem into review_notes.\n{listing}")
    raw = provider.complete_questions(_instruction(task, count=len(questions), language=language))
    for i, item in enumerate(raw[: len(base)]):
        notes = item.get("review_notes") if isinstance(item, dict) else None
        base[i]["review_notes"] = list(dict.fromkeys(base[i]["review_notes"] + list(notes or [])))
        base[i]["suggestion"] = clean_question_data(item)[0] if isinstance(item, dict) else None
    return {"provider": provider.name, "configured": True, "message": "", "items": base}


# --------------------------------------------------------------------------- offline generator
def _sentences(text):
    parts = re.split(r"(?<=[.!?。])\s+|\n+", text)
    return [p.strip() for p in parts if 30 <= len(p.strip()) <= 400]


def _keywords(sentence):
    words = re.findall(r"[^\W\d_][\w'’-]{3,}", sentence, re.U)
    return [w for w in words if w.lower() not in STOPWORDS]


def _heuristic_generate(*, topic, text, count, question_type):
    if not text.strip():
        drafts = [{
            "text": f"[Draft] {topic or 'Topic'}: question {i + 1} - edit this text",
            "question_type": "single",
            "options": [{"text": f"Option {c}", "is_correct": c == "A"} for c in "ABCD"],
            "explanation": "",
            "review_notes": ["Template only - the offline generator cannot invent facts about a topic."],
        } for i in range(count)]
        return drafts, _("No AI provider is configured, so these are editable templates. Paste source text to get "
                         "real questions offline, or configure AI_PROVIDER/AI_API_KEY.")
    sentences = _sentences(text)
    vocab = list(dict.fromkeys(w for s in sentences for w in _keywords(s)))
    rng = random.Random(len(text))
    rng.shuffle(sentences)
    out = []
    for sentence in sentences:
        if len(out) >= count:
            break
        keys = sorted(_keywords(sentence), key=len, reverse=True)
        if not keys:
            continue
        answer = keys[0]
        if question_type == "true_false" or (question_type is None and len(out) % 3 == 2 and len(vocab) > 4):
            swap = rng.choice([w for w in vocab if w != answer] or [answer])
            truthful = rng.random() < 0.5 or swap == answer
            statement = sentence if truthful else sentence.replace(answer, swap, 1)
            out.append({"text": statement, "question_type": "true_false",
                        "options": [{"text": "True", "is_correct": truthful}, {"text": "False", "is_correct": not truthful}],
                        "explanation": sentence})
            continue
        distractors = [w for w in vocab if w.lower() != answer.lower() and abs(len(w) - len(answer)) <= 4]
        rng.shuffle(distractors)
        if len(distractors) < 3:
            continue
        options = [{"text": answer, "is_correct": True}] + [{"text": d, "is_correct": False} for d in distractors[:3]]
        rng.shuffle(options)
        blank = re.sub(re.escape(answer), "_____", sentence, count=1)
        out.append({"text": blank, "question_type": "single", "options": options, "explanation": sentence})
    note = _("Offline generator: fill-in-the-blank and true/false questions built from your text. Review before saving.")
    if len(out) < count:
        note += " " + _("Only %(n)s questions could be built from this text.") % {"n": len(out)}
    return out, note
