"""Robust CSV / TSV / JSON question import.

Why the old importer rejected 51 valid rows
-------------------------------------------
The previous implementation is not available in this repository, so its exact
code could not be inspected. The failure pattern ("many valid rows rejected at
once") is produced by any of these, all of which are handled here:

1. Hard-coded comma delimiter. Excel in uz/ru/tr/fr/de locales saves CSV with
   ``;`` - every row then parses as ONE column and is rejected.
2. UTF-8 BOM (``\\ufeff``) glued to the first header (``\\ufeffquestion``), so the
   required ``question`` column is "missing" and every row fails.
3. Only English, exact header names accepted (``Savol``, ``Вопрос``, ``Option A``,
   ``variant_a`` ... rejected).
4. A fixed number of option columns (rows with 3 or 5 options rejected; empty
   trailing cells treated as invalid options).
5. Correct answer accepted in only one representation (index *or* letter *or*
   text), plus 0-based vs 1-based index confusion.
6. Cyrillic files saved as Windows-1251 instead of UTF-8.
7. Multi-line quoted cells split into broken rows by naive ``split("\\n")``.

This module detects encoding and delimiter, maps headers in all seven UI
languages, accepts any number of options, resolves correct answers given as
indexes (0/1-based, auto-detected per file), letters, text or markers, and
reports problems per row so valid rows are never discarded with invalid ones.
"""
import csv
import io
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass, field

from django.conf import settings
from django.utils.translation import gettext as _

from apps.questions.models import QuestionType, compute_content_hash
from apps.questions.services import FALSE_WORDS, TRUE_WORDS, clean_question_data

CANDIDATE_DELIMITERS = [",", ";", "\t", "|"]
LETTERS = "abcdefghij"

# --------------------------------------------------------------------------- header aliases
_ALIASES = {
    "text": [
        "question", "question_text", "questiontext", "text", "q", "prompt", "title", "savol", "savol_matni", "savollar",
        "вопрос", "текст_вопроса", "текст", "soru", "soru_metni", "question_texte", "énoncé", "enonce", "frage",
        "fragetext", "سؤال", "السؤال", "نص_السؤال",
    ],
    "question_type": ["type", "question_type", "qtype", "kind", "turi", "savol_turi", "тип", "tür", "tur", "typ", "نوع"],
    "correct": [
        "correct", "correct_answer", "correct_answers", "correctanswer", "answer", "answers_correct", "right_answer",
        "right", "key", "answer_key", "solution", "correct_option", "correct_options", "correct_index",
        "javob", "to'g'ri_javob", "togri_javob", "tog'ri_javob", "to‘g‘ri_javob", "to'g'ri", "togri", "kalit",
        "правильный_ответ", "правильный", "ответ", "верный_ответ", "doğru_cevap", "dogru_cevap", "doğru", "cevap",
        "bonne_réponse", "bonne_reponse", "réponse", "reponse", "réponse_correcte", "richtige_antwort", "lösung",
        "loesung", "antwort_richtig", "الإجابة_الصحيحة", "الاجابة_الصحيحة", "الجواب", "الإجابة",
    ],
    "explanation": [
        "explanation", "explain", "rationale", "feedback", "note", "notes", "izoh", "tushuntirish", "изъяснение",
        "объяснение", "пояснение", "açıklama", "aciklama", "explication", "erklärung", "erklaerung", "شرح", "تفسير",
    ],
    "difficulty": ["difficulty", "level", "complexity", "qiyinlik", "daraja", "сложность", "уровень", "zorluk",
                   "seviye", "difficulté", "difficulte", "niveau", "schwierigkeit", "stufe", "الصعوبة", "المستوى"],
    "time_limit": ["time", "timer", "time_limit", "timelimit", "seconds", "duration", "time_sec", "time_(sec)",
                   "vaqt", "soniya", "время", "таймер", "секунды", "süre", "sure", "zaman", "temps", "durée",
                   "zeit", "dauer", "الوقت", "المدة"],
    "points": ["points", "point", "score", "marks", "mark", "weight", "ball", "ballar", "баллы", "балл", "очки",
               "puan", "puanlar", "punkte", "punkt", "النقاط", "الدرجة"],
    "topic": ["topic", "category", "subject", "theme", "section", "mavzu", "kategoriya", "fan", "тема", "категория",
              "предмет", "konu", "kategori", "thème", "theme_fr", "catégorie", "thema", "kategorie", "fach",
              "الموضوع", "الفئة"],
    "tags": ["tags", "tag", "keywords", "teglar", "теги", "etiketler", "étiquettes", "schlagwörter", "الوسوم"],
    "image_url": ["image", "image_url", "img", "picture", "rasm", "изображение", "картинка", "resim", "görsel",
                  "bild", "صورة"],
    "options": ["options", "choices", "answers", "variants", "variantlar", "javoblar", "варианты", "ответы",
                "seçenekler", "secenekler", "şıklar", "choix", "réponses", "antworten", "optionen", "الخيارات"],
    "round": ["round", "round_title", "raund", "тур", "раунд", "tur_adı", "manche", "runde", "الجولة"],
}
_OPTION_WORDS = (
    "option", "opt", "answer", "ans", "choice", "variant", "javob", "variant", "вариант", "ответ", "seçenek",
    "secenek", "şık", "sik", "cevap", "réponse", "reponse", "choix", "antwort", "wahl", "möglichkeit", "خيار",
    "إجابة", "اجابة",
)
_WRONG_WORDS = ("wrong", "incorrect", "distractor", "false_answer", "noto'g'ri", "notogri", "неправильный",
                "неверный", "yanlış", "yanlis", "faux", "falsch", "خطأ")
OPTION_RE = re.compile(
    r"^(?:" + "|".join(re.escape(w) for w in _OPTION_WORDS) + r")[_\s\-]*(?:#|no\.?|n°)?[_\s\-]*([a-j]|\d{1,2})\)?$"
)
BARE_OPTION_RE = re.compile(r"^\(?([a-j])[\)\.]?$")
WRONG_RE = re.compile(r"^(?:" + "|".join(re.escape(w) for w in _WRONG_WORDS) + r")[_\s\-]*(?:answer|option|javob)?[_\s\-]*(\d{0,2})$")

ALIAS_LOOKUP = {}
for _field, _names in _ALIASES.items():
    for _n in _names:
        ALIAS_LOOKUP[_n] = _field


def normalize_header(value):
    value = str(value or "").replace("﻿", "").strip().strip('"').strip("'").strip().lower()
    value = value.replace("ʻ", "'").replace("’", "'").replace("‘", "'").replace("`", "'")
    value = re.sub(r"[\s\-\./]+", "_", value)
    return value.strip("_:")


@dataclass
class ColumnMapping:
    text: int | None = None
    question_type: int | None = None
    correct: int | None = None
    explanation: int | None = None
    difficulty: int | None = None
    time_limit: int | None = None
    points: int | None = None
    topic: int | None = None
    tags: int | None = None
    image_url: int | None = None
    round: int | None = None
    options_cell: int | None = None
    options: list = field(default_factory=list)
    wrong: list = field(default_factory=list)

    def as_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        m = cls()
        for key, value in (data or {}).items():
            if not hasattr(m, key):
                continue
            if key in ("options", "wrong"):
                setattr(m, key, [int(v) for v in (value or [])])
            else:
                setattr(m, key, None if value in (None, "", -1) else int(value))
        return m


def map_headers(headers):
    """Return (mapping, matched_count, unknown_headers)."""
    mapping = ColumnMapping()
    matched = 0
    unknown = []
    option_cols = []
    for idx, raw in enumerate(headers):
        name = normalize_header(raw)
        if not name:
            continue
        target = ALIAS_LOOKUP.get(name)
        if target == "options":
            mapping.options_cell = idx
            matched += 1
            continue
        if target and getattr(mapping, target) is None:
            setattr(mapping, target, idx)
            matched += 1
            continue
        m = OPTION_RE.match(name) or BARE_OPTION_RE.match(name)
        if m:
            key = m.group(1)
            order = LETTERS.index(key) if key in LETTERS else int(key)
            option_cols.append((order, idx))
            matched += 1
            continue
        if WRONG_RE.match(name):
            mapping.wrong.append(idx)
            matched += 1
            continue
        unknown.append(raw)
    mapping.options = [idx for _, idx in sorted(option_cols)]
    return mapping, matched, unknown


# --------------------------------------------------------------------------- decoding & delimiter
def decode_bytes(raw):
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", errors="replace"), "utf-8-sig"
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16"), "utf-16"
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    cyr = raw.decode("cp1251", errors="replace")
    cyr_letters = sum(1 for ch in cyr if "Ѐ" <= ch <= "ӿ")
    letters = sum(1 for ch in cyr if ch.isalpha()) or 1
    if cyr_letters / letters > 0.3:
        return cyr, "cp1251"
    try:
        return raw.decode("cp1254"), "cp1254"  # Turkish Windows
    except UnicodeDecodeError:
        return raw.decode("latin-1"), "latin-1"


def detect_delimiter(text):
    lines = text.splitlines()
    if lines and lines[0].lower().startswith("sep=") and len(lines[0]) <= 6:
        return lines[0][4:5] or ",", True
    sample = "\n".join(lines[:60])
    best, best_score = ",", -1.0
    for delim in CANDIDATE_DELIMITERS:
        try:
            rows = [r for r in csv.reader(io.StringIO(sample, newline=""), delimiter=delim) if any(c.strip() for c in r)]
        except csv.Error:
            continue
        if not rows:
            continue
        widths = Counter(len(r) for r in rows)
        mode, freq = widths.most_common(1)[0]
        if mode < 2:
            continue
        # consistency first, then the number of columns
        score = freq / len(rows) + min(mode, 30) / 100
        if score > best_score:
            best, best_score = delim, score
    return best, False


# --------------------------------------------------------------------------- correct-answer resolution
_MARKER_RE = re.compile(r"^\s*(\*|\+|✓|✔|\[x\]|\(x\))\s*|\s*(\*|✓|✔|\(correct\)|\(to'g'ri\)|\(верно\))\s*$", re.I)
_PREFIX_RE = re.compile(r"^\(?([a-j])[\)\.:]\s+", re.I)


def _norm(value):
    return re.sub(r"\s+", " ", str(value or "").strip().casefold())


def strip_marker(text):
    """'*Paris' / 'Paris ✓' -> ('Paris', True)."""
    cleaned, n = _MARKER_RE.subn("", str(text))
    return cleaned.strip(), n > 0


def resolve_correct(value, options, *, zero_based=False, qtype=None):
    """Return (set_of_indexes, error_or_None)."""
    raw = str(value if value is not None else "").strip()
    if not raw:
        return set(), _("Correct answer is empty.")
    norm_opts = [_norm(o) for o in options]
    stripped_opts = [_norm(_PREFIX_RE.sub("", o)) for o in options]

    # 1. whole value equals an option text
    nv = _norm(raw)
    for i, (a, b) in enumerate(zip(norm_opts, stripped_opts)):
        if nv == a or nv == b:
            return {i}, None

    # 2. true/false words for two-option questions
    if len(options) == 2 and (qtype in (None, "", QuestionType.TRUE_FALSE)):
        if nv in TRUE_WORDS or nv in FALSE_WORDS:
            want_true = nv in TRUE_WORDS
            for i, o in enumerate(norm_opts):
                if (o in TRUE_WORDS) == want_true and (o in TRUE_WORDS or o in FALSE_WORDS):
                    return {i}, None

    # 3. tokens: indexes / letters / texts
    tokens = [t for t in re.split(r"\s*(?:[,;|/&+]|\band\b|\bva\b|\bи\b|\bve\b|\bet\b|\bund\b)\s*", raw, flags=re.I) if t.strip()]
    if len(tokens) == 1 and re.fullmatch(r"[a-jA-J]{2,10}", raw) and len(set(raw.lower())) == len(raw):
        tokens = list(raw)  # "AC" -> A, C
    found = set()
    for tok in tokens:
        t = tok.strip().strip("()[]{}.\"'")
        tn = _norm(t)
        idx = None
        if re.fullmatch(r"\d{1,2}", t):
            n = int(t)
            idx = n if zero_based else n - 1
        elif re.fullmatch(r"[a-jA-J]", t):
            idx = LETTERS.index(t.lower())
        else:
            m = re.match(r"^(?:option|variant|answer|javob|вариант)?\s*([a-jA-J])[\)\.:]?$", t, re.I)
            if m:
                idx = LETTERS.index(m.group(1).lower())
            else:
                for i, (a, b) in enumerate(zip(norm_opts, stripped_opts)):
                    if tn == a or tn == b:
                        idx = i
                        break
        if idx is None or not 0 <= idx < len(options):
            return set(), _("Correct answer '%(v)s' does not match any of the %(n)s options.") % {"v": raw, "n": len(options)}
        found.add(idx)
    return found, None


# --------------------------------------------------------------------------- results
@dataclass
class ParsedRow:
    row: int
    data: dict
    raw: dict
    errors: list
    warnings: list
    duplicate: bool = False
    status: str = "valid"

    def as_dict(self):
        return asdict(self)


@dataclass
class ParseReport:
    format: str
    encoding: str = "utf-8"
    delimiter: str = ","
    has_header: bool = True
    headers: list = field(default_factory=list)
    unknown_headers: list = field(default_factory=list)
    mapping: dict = field(default_factory=dict)
    zero_based_indexes: bool = False
    rows: list = field(default_factory=list)
    file_errors: list = field(default_factory=list)
    quiz: dict | None = None
    rounds: list = field(default_factory=list)

    @property
    def summary(self):
        c = Counter(r.status for r in self.rows)
        return {"total": len(self.rows), "valid": c["valid"], "invalid": c["invalid"], "duplicate": c["duplicate"]}

    def as_dict(self):
        return {
            "format": self.format, "encoding": self.encoding, "delimiter": self.delimiter,
            "has_header": self.has_header, "headers": self.headers, "unknown_headers": self.unknown_headers,
            "mapping": self.mapping, "zero_based_indexes": self.zero_based_indexes,
            "rows": [r.as_dict() for r in self.rows], "file_errors": self.file_errors,
            "summary": self.summary, "quiz": self.quiz, "rounds": self.rounds,
        }


class ImportFileError(Exception):
    pass


def validate_upload(uploaded, allowed_ext):
    max_bytes = settings.IMTIHON["IMPORT_MAX_BYTES"]
    name = (getattr(uploaded, "name", "") or "").lower()
    if not name.endswith(allowed_ext):
        raise ImportFileError(_("Unsupported file type. Allowed: %(ext)s") % {"ext": ", ".join(allowed_ext)})
    if uploaded.size > max_bytes:
        raise ImportFileError(_("File is too large (max %(mb)s MB).") % {"mb": max_bytes // (1024 * 1024)})
    raw = uploaded.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise ImportFileError(_("File is too large."))
    if b"\x00" in raw[:4096] and not raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise ImportFileError(_("The file looks binary (e.g. .xlsx). Save it as CSV (UTF-8) and try again."))
    return raw


# --------------------------------------------------------------------------- CSV
def _looks_like_correct(value):
    v = str(value or "").strip()
    return bool(re.fullmatch(r"(?:[a-jA-J]|\d{1,2})(?:\s*[,;]\s*(?:[a-jA-J]|\d{1,2}))*", v))


def _positional_mapping(rows):
    width = Counter(len([c for c in r]) for r in rows[:50]).most_common(1)[0][0]
    m = ColumnMapping(text=0)
    last = width - 1
    sample = rows[:50]
    def ratio(col):
        vals = [r[col] for r in sample if len(r) > col and str(r[col]).strip()]
        return sum(_looks_like_correct(v) for v in vals) / (len(vals) or 1)
    if width >= 4 and ratio(last) < 0.5 and ratio(last - 1) >= 0.5:
        m.correct, m.explanation = last - 1, last
        m.options = list(range(1, last - 1))
    else:
        m.correct = last
        m.options = list(range(1, last))
    return m


def parse_csv(raw_bytes, *, delimiter=None, mapping=None, has_header=None):
    text, encoding = decode_bytes(raw_bytes)
    detected, sep_line = detect_delimiter(text)
    delimiter = delimiter or detected
    if delimiter == "\\t":
        delimiter = "\t"
    report = ParseReport(format="csv", encoding=encoding, delimiter=delimiter)
    if sep_line:
        text = text.split("\n", 1)[1] if "\n" in text else ""

    try:
        all_rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, skipinitialspace=False))
    except csv.Error as exc:
        report.file_errors.append(_("Could not read CSV: %(e)s") % {"e": exc})
        return report
    # remember physical row numbers, drop blank / comment rows
    numbered = [(i + 1, [c.strip() for c in r]) for i, r in enumerate(all_rows)]
    numbered = [(n, r) for n, r in numbered if any(r) and not r[0].startswith("#")]
    if not numbered:
        report.file_errors.append(_("The file contains no rows."))
        return report

    max_rows = settings.IMTIHON["IMPORT_MAX_ROWS"]
    header_map, matched, unknown = map_headers(numbered[0][1])
    header_detected = matched >= 2 and header_map.text is not None
    if has_header is None:
        has_header = header_detected
    report.has_header = has_header
    if has_header:
        report.headers = numbered[0][1]
        report.unknown_headers = unknown
        data_rows = numbered[1:]
    else:
        report.headers = [f"column_{i + 1}" for i in range(max(len(r) for _, r in numbered))]
        data_rows = numbered

    if mapping:
        col_map = ColumnMapping.from_dict(mapping)
    elif has_header and header_detected:
        col_map = header_map
    else:
        col_map = _positional_mapping([r for _, r in data_rows] or [numbered[0][1]])
    if col_map.text is None:
        report.file_errors.append(_("Could not find the question column. Map the columns manually."))
        report.mapping = col_map.as_dict()
        return report
    report.mapping = col_map.as_dict()

    if len(data_rows) > max_rows:
        report.file_errors.append(_("Only the first %(n)s rows were read.") % {"n": max_rows})
        data_rows = data_rows[:max_rows]

    # 0-based or 1-based numeric answers? Decide once per file.
    if col_map.correct is not None:
        nums = [r[col_map.correct] for _, r in data_rows if len(r) > col_map.correct and r[col_map.correct].strip().isdigit()]
        report.zero_based_indexes = any(v.strip() == "0" for v in nums)

    for row_number, cells in data_rows:
        report.rows.append(_parse_csv_row(row_number, cells, col_map, report))
    return report


def _cell(cells, idx):
    return cells[idx].strip() if idx is not None and idx < len(cells) else ""


def _parse_csv_row(row_number, cells, m, report):
    raw = {(report.headers[i] if i < len(report.headers) else f"column_{i + 1}"): v for i, v in enumerate(cells)}
    warnings = []
    options, marked = [], []
    if m.options:
        for idx in m.options:
            val = _cell(cells, idx)
            if val:
                txt, is_marked = strip_marker(val)
                options.append(txt)
                marked.append(is_marked)
    elif m.options_cell is not None:
        blob = _cell(cells, m.options_cell)
        parts = re.split(r"\s*\|\s*|\n|\s*;\s*", blob) if blob else []
        for p in parts:
            if p.strip():
                txt, is_marked = strip_marker(p)
                options.append(txt)
                marked.append(is_marked)

    correct_value = _cell(cells, m.correct)
    qtype = _cell(cells, m.question_type)
    correct_idx, err = set(), None

    if m.wrong and not m.options and m.options_cell is None:
        # "question, correct answer (text), wrong 1, wrong 2 ..." layout
        if correct_value:
            options = [correct_value] + [_cell(cells, i) for i in m.wrong if _cell(cells, i)]
            correct_idx = {0}
    elif correct_value:
        correct_idx, err = resolve_correct(correct_value, options, zero_based=report.zero_based_indexes, qtype=qtype)
        if err and len(options) == 0 and _norm(correct_value) in TRUE_WORDS | FALSE_WORDS:
            options = ["True", "False"]
            correct_idx, err = ({0} if _norm(correct_value) in TRUE_WORDS else {1}), None
            qtype = qtype or QuestionType.TRUE_FALSE
    elif any(marked):
        correct_idx = {i for i, flag in enumerate(marked) if flag}
        warnings.append(_("Correct answer taken from the marker in the option text."))

    data = {
        "text": _cell(cells, m.text),
        "question_type": qtype,
        "options": [{"text": t, "is_correct": i in correct_idx} for i, t in enumerate(options)],
        "explanation": _cell(cells, m.explanation),
        "difficulty": _cell(cells, m.difficulty),
        "time_limit": _cell(cells, m.time_limit),
        "points": _cell(cells, m.points),
        "topic": _cell(cells, m.topic),
        "tags": _cell(cells, m.tags),
        "image_url": _cell(cells, m.image_url),
    }
    round_title = _cell(cells, m.round)
    clean, errors = clean_question_data(data)
    if err:
        errors = [err] + [e for e in errors if "correct" not in e.lower()]
    if round_title:
        clean["round"] = round_title
    # keep original values so the user can fix and retry
    if errors:
        clean["correct_raw"] = correct_value
    return ParsedRow(row=row_number, data=clean, raw=raw, errors=errors, warnings=warnings,
                     status="invalid" if errors else "valid")


# --------------------------------------------------------------------------- JSON
_JSON_KEYS = {
    "text": ("text", "question", "question_text", "title", "prompt", "savol", "вопрос", "soru", "frage", "سؤال"),
    "options": ("options", "answers", "choices", "variants", "variantlar", "варианты"),
    "correct": ("correct", "correct_answer", "correct_answers", "answer", "answer_index", "correct_index",
                "correctIndex", "correctAnswer", "javob", "ответ"),
    "question_type": ("question_type", "type", "questionType", "kind"),
    "explanation": ("explanation", "explain", "rationale", "izoh"),
    "difficulty": ("difficulty", "level"),
    "time_limit": ("time_limit", "timeLimit", "timer", "time", "seconds"),
    "points": ("points", "score", "marks", "ball"),
    "topic": ("topic", "category", "subject", "mavzu"),
    "tags": ("tags",),
    "image_url": ("image_url", "imageUrl", "image"),
    "round": ("round", "round_title"),
}


def _first(item, keys):
    for k in keys:
        if k in item and item[k] not in (None, ""):
            return item[k]
    return None


def parse_json_item(item, index):
    if not isinstance(item, dict):
        return ParsedRow(row=index, data={}, raw={"value": str(item)[:200]}, errors=[_("Item is not an object.")],
                         warnings=[], status="invalid")
    raw_opts = _first(item, _JSON_KEYS["options"]) or []
    if isinstance(raw_opts, dict):  # {"A": "...", "B": "..."}
        raw_opts = [raw_opts[k] for k in sorted(raw_opts)]
    if isinstance(raw_opts, str):
        raw_opts = [p for p in re.split(r"\s*\|\s*|\n", raw_opts) if p.strip()]
    options, flags = [], []
    for opt in raw_opts:
        if isinstance(opt, dict):
            options.append(str(opt.get("text") or opt.get("option") or opt.get("value") or "").strip())
            flags.append(bool(opt.get("is_correct", opt.get("correct", opt.get("isCorrect", False)))))
        else:
            txt, marked = strip_marker(opt)
            options.append(txt)
            flags.append(marked)
    correct = _first(item, _JSON_KEYS["correct"])
    qtype = _first(item, _JSON_KEYS["question_type"]) or ""
    err = None
    if correct is not None and not any(flags):
        values = correct if isinstance(correct, list) else [correct]
        idxs = set()
        for v in values:
            if isinstance(v, bool):
                v = "true" if v else "false"
                if not options:
                    options, flags = ["True", "False"], [False, False]
            if isinstance(v, int):
                # JSON integers are treated as 0-based (programmatic sources)
                found = {v} if 0 <= v < len(options) else set()
                if not found:
                    err = _("Correct index %(v)s is out of range.") % {"v": v}
            else:
                found, err = resolve_correct(v, options, qtype=qtype)
            if err:
                break
            idxs |= found
        flags = [i in idxs for i in range(len(options))]
    data = {
        "text": _first(item, _JSON_KEYS["text"]) or "",
        "question_type": qtype,
        "options": [{"text": t, "is_correct": f} for t, f in zip(options, flags)],
    }
    for key in ("explanation", "difficulty", "time_limit", "points", "topic", "tags", "image_url"):
        data[key] = _first(item, _JSON_KEYS[key])
    clean, errors = clean_question_data(data)
    if err:
        errors = [err] + [e for e in errors if "correct" not in e.lower()]
    round_title = _first(item, _JSON_KEYS["round"])
    if round_title:
        clean["round"] = str(round_title)[:150]
    raw = {k: (v if isinstance(v, (str, int, float, bool)) or v is None else json.dumps(v, ensure_ascii=False)[:500])
           for k, v in list(item.items())[:20]}
    return ParsedRow(row=index, data=clean, raw=raw, errors=errors, warnings=[], status="invalid" if errors else "valid")


def parse_json(raw_bytes):
    text, encoding = decode_bytes(raw_bytes)
    report = ParseReport(format="json", encoding=encoding, delimiter="")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        report.file_errors.append(_("Invalid JSON: %(e)s (line %(l)s)") % {"e": exc.msg, "l": exc.lineno})
        return report
    if isinstance(payload, dict):
        report.quiz = payload.get("quiz") if isinstance(payload.get("quiz"), dict) else None
        report.rounds = payload.get("rounds") if isinstance(payload.get("rounds"), list) else []
        items = payload.get("questions")
        if items is None:
            items = [payload] if _first(payload, _JSON_KEYS["text"]) else []
    elif isinstance(payload, list):
        items = payload
    else:
        report.file_errors.append(_("JSON must be a list of questions or an object with a 'questions' list."))
        return report
    if not isinstance(items, list):
        report.file_errors.append(_("'questions' must be a list."))
        return report
    max_rows = settings.IMTIHON["IMPORT_MAX_ROWS"]
    if len(items) > max_rows:
        report.file_errors.append(_("Only the first %(n)s questions were read.") % {"n": max_rows})
        items = items[:max_rows]
    for i, item in enumerate(items, start=1):
        report.rows.append(parse_json_item(item, i))
    return report


# --------------------------------------------------------------------------- duplicates
def mark_duplicates(report, owner):
    from apps.questions.models import Question

    hashes = {}
    for row in report.rows:
        if row.data.get("text") and row.data.get("options"):
            hashes[row.row] = compute_content_hash(row.data["text"], [o["text"] for o in row.data["options"]])
    existing = set(
        Question.objects.filter(owner=owner, content_hash__in=set(hashes.values())).values_list("content_hash", flat=True)
    )
    seen = set()
    for row in report.rows:
        h = hashes.get(row.row)
        if not h:
            continue
        if h in existing:
            row.duplicate = True
            row.warnings.append(_("This question already exists in your question bank."))
        elif h in seen:
            row.duplicate = True
            row.warnings.append(_("Duplicate of an earlier row in this file."))
        seen.add(h)
        if row.duplicate and row.status == "valid":
            row.status = "duplicate"
    return report
