"""CSV / JSON import. Includes a 51-row regression file reproducing the formats
that made the old importer reject valid questions."""
import json

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.question_bank import importers
from apps.questions.models import Question

pytestmark = pytest.mark.django_db


def preview(client, content: bytes, name="q.csv", **data):
    upload = SimpleUploadedFile(name, content, content_type="text/csv")
    return client.post("/api/question-bank/import/preview/", {"file": upload, **data}, format="multipart")


def commit(client, rows, **extra):
    return client.post("/api/question-bank/import/commit/", {"rows": rows, **extra}, format="json")


def regression_51_rows():
    """Excel (uz locale) export: UTF-8 BOM, ';' separator, Uzbek headers,
    letter answers, 3-5 options, quoted cells with ';' and newlines."""
    lines = ["Savol;Variant A;Variant B;Variant C;Variant D;Variant E;To'g'ri javob;Izoh;Qiyinlik;Vaqt;Ball"]
    for i in range(51):
        n_opts = 3 + i % 3
        opts = [f"Javob {i}.{j}" for j in range(n_opts)] + [""] * (5 - n_opts)
        if i % 10 == 0:
            opts[0] = f'"Javob; nuqta-vergul bilan {i}"'
        text = f'"Savol {i}:\nikkinchi qator"' if i % 7 == 0 else f"Savol raqami {i}?"
        letter = "ABCDE"[i % n_opts]
        lines.append(";".join([text] + opts + [letter, f"Izoh {i}", ["oson", "o'rta", "qiyin"][i % 3], "30", "2"]))
    return ("﻿" + "\r\n".join(lines)).encode("utf-8")


def test_regression_51_rows_all_accepted(api, creator):
    resp = preview(api(creator), regression_51_rows())
    assert resp.status_code == 200, resp.data
    data = resp.data
    assert data["delimiter"] == ";" and data["encoding"] == "utf-8-sig" and data["has_header"]
    bad = [r for r in data["rows"] if r["status"] != "valid"]
    assert data["summary"]["valid"] == 51, bad[:3]
    first = data["rows"][0]["data"]
    assert first["difficulty"] == "easy" and first["time_limit"] == 30 and first["points"] == 2
    assert "\n" in data["rows"][0]["data"]["text"]  # multi-line cell preserved
    result = commit(api(creator), [{"row": r["row"], "data": r["data"]} for r in data["rows"]])
    assert result.status_code == 201 and result.data["summary"]["created"] == 51
    assert Question.objects.filter(owner=creator, source="csv").count() == 51


@pytest.mark.parametrize("delimiter", [",", ";", "\t", "|"])
def test_delimiter_detection(delimiter):
    rows = [["question", "a", "b", "c", "answer"], ["2+2?", "3", "4", "5", "B"], ["Capital of France?", "Paris", "Rome", "Oslo", "Paris"]]
    raw = "\n".join(delimiter.join(r) for r in rows).encode()
    report = importers.parse_csv(raw)
    assert report.delimiter == delimiter
    assert [r.status for r in report.rows] == ["valid", "valid"]
    assert [o["is_correct"] for o in report.rows[0].data["options"]] == [False, True, False]
    assert report.rows[1].data["options"][0]["is_correct"]


def test_header_aliases_in_all_languages():
    for header in [
        "question,option_1,option_2,correct",
        "Вопрос,Вариант 1,Вариант 2,Правильный ответ",
        "Soru,Seçenek A,Seçenek B,Doğru cevap",
        "Question,Réponse A,Réponse B,Bonne réponse",
        "Frage,Antwort A,Antwort B,Richtige Antwort",
        "سؤال,خيار 1,خيار 2,الإجابة الصحيحة",
    ]:
        report = importers.parse_csv(f"{header}\nQ?,yes,no,1\n".encode())
        assert report.rows[0].status == "valid", (header, report.rows[0].errors, report.mapping)


def test_correct_answer_representations():
    raw = (
        "question,a,b,c,d,correct\n"
        "Index?,w,x,y,z,3\n"
        "Letter?,w,x,y,z,c\n"
        "Letter paren?,w,x,y,z,C)\n"
        "Text?,w,x,y,z,y\n"
        "Multi?,w,x,y,z,\"A, C\"\n"
        "Multi letters?,w,x,y,z,AC\n"
        "Option prefix?,w,x,y,z,Option C\n"
    ).encode()
    report = importers.parse_csv(raw)
    for row in report.rows:
        assert row.status == "valid", (row.row, row.errors)
        flags = [o["is_correct"] for o in row.data["options"]]
        assert flags[2], row.data["text"]
    assert report.rows[4].data["question_type"] == "multiple"


def test_zero_based_index_detected_per_file():
    report = importers.parse_csv(b"question,a,b,c,answer\nQ1?,x,y,z,0\nQ2?,x,y,z,2\n")
    assert report.zero_based_indexes
    assert report.rows[0].data["options"][0]["is_correct"]
    assert report.rows[1].data["options"][2]["is_correct"]


def test_wrong_answer_layout_and_options_cell_and_markers():
    r1 = importers.parse_csv(b"question,correct answer,wrong 1,wrong 2\nSky colour?,Blue,Green,Red\n")
    assert r1.rows[0].status == "valid" and r1.rows[0].data["options"][0] == {"id": None, "text": "Blue", "is_correct": True, "order": 0}
    r2 = importers.parse_csv(b"question,options,answer\nPick?,one | two | three,two\n")
    assert r2.rows[0].status == "valid" and r2.rows[0].data["options"][1]["is_correct"]
    r3 = importers.parse_csv(b"question,a,b,c\nMarked?,one,*two,three\n")
    assert r3.rows[0].status == "valid" and r3.rows[0].data["options"][1]["is_correct"]
    assert r3.rows[0].data["options"][1]["text"] == "two"


def test_true_false_without_options():
    report = importers.parse_csv("question,answer\nWater is wet,True\nFire is cold,Yolg'on\n".encode())
    assert [r.status for r in report.rows] == ["valid", "valid"]
    assert report.rows[1].data["question_type"] == "true_false"
    assert report.rows[1].data["options"][1]["is_correct"]


def test_headerless_positional_file():
    report = importers.parse_csv(b"2+2?,3,4,5,B,Basic maths\n3+3?,6,7,8,A,More maths\n")
    assert not report.has_header
    assert [r.status for r in report.rows] == ["valid", "valid"]
    assert report.rows[0].data["explanation"] == "Basic maths"


def test_cp1251_encoded_cyrillic():
    raw = "Вопрос;Вариант 1;Вариант 2;Ответ\nСтолица России?;Москва;Киев;1\n".encode("cp1251")
    report = importers.parse_csv(raw)
    assert report.encoding == "cp1251" and report.rows[0].status == "valid"
    assert report.rows[0].data["text"] == "Столица России?"


def test_unknown_columns_do_not_break_import():
    report = importers.parse_csv(b"id,question,a,b,answer,created by,notes2\n1,Q?,x,y,a,me,whatever\n")
    assert report.rows[0].status == "valid"
    assert "id" in report.unknown_headers


def test_partial_import_with_error_reporting_and_retry(api, creator):
    raw = b"question,a,b,c,answer\nGood one?,x,y,z,A\nBad answer?,x,y,z,F\n,x,y,z,A\nAlso good?,x,y,z,b\n"
    data = preview(api(creator), raw).data
    assert data["summary"] == {"total": 4, "valid": 2, "invalid": 2, "duplicate": 0}
    bad = {r["row"]: r for r in data["rows"] if r["status"] == "invalid"}
    assert "does not match" in bad[3]["errors"][0]
    assert any("required" in e for e in bad[4]["errors"])

    # commit everything: valid rows saved, invalid ones reported back (not lost)
    res = commit(api(creator), [{"row": r["row"], "data": r["data"]} for r in data["rows"]])
    assert res.data["summary"] == {"created": 2, "failed": 2, "skipped": 0}

    # user fixes row 3 in the UI and retries only that row
    fixed = bad[3]["data"]
    fixed["options"][0]["is_correct"] = True
    retry = commit(api(creator), [{"row": 3, "data": fixed}])
    assert retry.data["summary"]["created"] == 1
    assert Question.objects.filter(owner=creator).count() == 3


def test_duplicate_detection(api, creator):
    raw = b"question,a,b,answer\nSame?,x,y,A\nSame?,x,y,A\n"
    first = preview(api(creator), raw).data
    assert first["rows"][1]["status"] == "duplicate"
    commit(api(creator), [{"row": r["row"], "data": r["data"]} for r in first["rows"]])
    assert Question.objects.filter(owner=creator).count() == 1  # in-file duplicate skipped
    second = preview(api(creator), raw).data
    assert all(r["duplicate"] for r in second["rows"])


def test_column_mapping_override(api, creator):
    raw = b"col1,col2,col3,col4\nfoo,bar,Q text?,2\n"
    mapping = {"text": 2, "options": [0, 1], "correct": 3}
    data = preview(api(creator), raw, mapping=json.dumps(mapping), has_header="true").data
    assert data["rows"][0]["status"] == "valid"
    assert data["rows"][0]["data"]["options"][1]["is_correct"]


def test_upload_validation(api, creator, settings):
    c = api(creator)
    assert preview(c, b"x", name="q.exe").status_code == 400
    assert preview(c, b"PK\x03\x04\x00\x00binary", name="q.csv").status_code == 400
    settings.IMTIHON = {**settings.IMTIHON, "IMPORT_MAX_BYTES": 100}
    assert preview(c, b"question,a,b,answer\n" * 20).status_code == 400


def test_import_requires_creator(api, student):
    assert preview(api(student), b"question,a,b,answer\nQ?,x,y,A\n").status_code == 403


def test_json_import_variants(api, creator):
    payload = [
        {"question": "JSON 1?", "options": ["a", "b", "c"], "answer": 1},
        {"text": "JSON 2?", "choices": [{"text": "x", "correct": True}, {"text": "y"}]},
        {"text": "JSON 3?", "answers": {"A": "p", "B": "q"}, "correct_answer": "B"},
        {"text": "JSON 4?", "correct": True},
        {"text": "Broken", "options": ["only one"]},
    ]
    upload = json.dumps(payload).encode()
    data = preview(api(creator), upload, name="q.json").data
    assert [r["status"] for r in data["rows"]] == ["valid", "valid", "valid", "valid", "invalid"]
    assert data["rows"][0]["data"]["options"][1]["is_correct"]  # JSON ints are 0-based
    assert data["rows"][3]["data"]["question_type"] == "true_false"


def test_invalid_json_reported(api, creator):
    resp = preview(api(creator), b"{not json", name="q.json")
    assert resp.status_code == 200 and resp.data["file_errors"]


def test_import_into_quiz_round(api, creator):
    c = api(creator)
    quiz = c.post("/api/quizzes/", {"title": "Target"}, format="json").data["id"]
    rnd = c.post("/api/rounds/", {"quiz": quiz, "title": "R1"}, format="json").data["id"]
    data = preview(c, b"question,a,b,answer\nIn round?,x,y,A\n").data
    res = commit(c, [{"row": r["row"], "data": r["data"]} for r in data["rows"]], quiz=quiz, round=rnd)
    assert res.status_code == 201
    links = c.get(f"/api/quizzes/{quiz}/questions/").data
    assert len(links) == 1 and links[0]["round"] == rnd
