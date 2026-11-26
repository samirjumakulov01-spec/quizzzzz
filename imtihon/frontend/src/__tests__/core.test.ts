import { AxiosError, AxiosHeaders } from "axios";
import { describe, expect, it } from "vitest";
import { emptyDraft, toDraft, validateDraft } from "../components/editor/QuestionForm";
import { DICTIONARIES, LANGUAGES, makeT } from "../i18n";
import en from "../i18n/locales/en";
import { errorMessage } from "../services/api";
import { THEMES } from "../themes/themes";

describe("i18n", () => {
  it("supports exactly the seven required languages", () => {
    expect(LANGUAGES.map((l) => l.code).sort()).toEqual(["ar", "de", "en", "fr", "ru", "tr", "uz"]);
    expect(LANGUAGES.find((l) => l.code === "ar")?.dir).toBe("rtl");
  });

  it("every locale translates every key", () => {
    const keys = Object.keys(en);
    for (const [code, dict] of Object.entries(DICTIONARIES)) {
      const missing = keys.filter((k) => !(k in dict) || !String(dict[k as keyof typeof dict]).trim());
      expect(missing, `missing in ${code}`).toEqual([]);
    }
  });

  it("interpolates variables", () => {
    expect(makeT("en")("play.question_of", { current: 3, total: 20 })).toBe("Question 3 of 20");
    expect(makeT("ru")("common.page", { page: 1, pages: 4 })).toBe("Страница 1 из 4");
  });
});

describe("themes", () => {
  it("has the seven premium themes", () => {
    expect(THEMES.map((t) => t.id)).toEqual(["midnight", "light", "oled", "cream", "ocean", "forest", "lavender"]);
  });
});

describe("errorMessage", () => {
  const make = (status: number, data: unknown) =>
    new AxiosError("x", "ERR", undefined, undefined, {
      status, data, statusText: "", headers: {}, config: { headers: new AxiosHeaders() },
    });

  it("prefers DRF detail", () => {
    expect(errorMessage(make(400, { detail: "Nope" }))).toBe("Nope");
  });
  it("flattens field errors", () => {
    expect(errorMessage(make(400, { email: ["Taken"], non_field_errors: ["Bad"] }))).toBe("email: Taken · Bad");
  });
  it("reports network errors", () => {
    expect(errorMessage(new AxiosError("Network Error"))).toMatch(/Network/);
  });
});

describe("question draft validation", () => {
  const t = makeT("en");
  it("accepts a valid single-choice question", () => {
    const d = { ...emptyDraft(), text: "2+2?", options: [{ text: "4", is_correct: true }, { text: "5", is_correct: false }] };
    expect(validateDraft(d, t)).toEqual([]);
  });
  it("rejects two correct answers for single choice", () => {
    const d = { ...emptyDraft(), text: "Q", options: [{ text: "a", is_correct: true }, { text: "b", is_correct: true }] };
    expect(validateDraft(d, t).length).toBeGreaterThan(0);
  });
  it("allows several correct answers for multiple choice", () => {
    const d = { ...emptyDraft("multiple"), text: "Q", options: [{ text: "a", is_correct: true }, { text: "b", is_correct: true }] };
    expect(validateDraft(d, t)).toEqual([]);
  });
  it("toDraft drops foreign keys such as link ids", () => {
    const draft = toDraft({ text: "x", options: [], ...({ id: 99, round: 3 } as object) });
    expect("round" in draft).toBe(false);
    expect(draft.id).toBeUndefined();
  });
});
