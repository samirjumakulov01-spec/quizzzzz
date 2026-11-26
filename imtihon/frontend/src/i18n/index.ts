import type { LanguageCode } from "../types";
import ar from "./locales/ar";
import de from "./locales/de";
import en, { type Dictionary, type TranslationKey } from "./locales/en";
import fr from "./locales/fr";
import ru from "./locales/ru";
import tr from "./locales/tr";
import uz from "./locales/uz";

export type { TranslationKey };

export const LANGUAGES: { code: LanguageCode; label: string; dir: "ltr" | "rtl" }[] = [
  { code: "uz", label: "O'zbekcha", dir: "ltr" },
  { code: "en", label: "English", dir: "ltr" },
  { code: "ru", label: "Русский", dir: "ltr" },
  { code: "tr", label: "Türkçe", dir: "ltr" },
  { code: "ar", label: "العربية", dir: "rtl" },
  { code: "fr", label: "Français", dir: "ltr" },
  { code: "de", label: "Deutsch", dir: "ltr" },
];

export const DICTIONARIES: Record<LanguageCode, Dictionary> = { uz, en, ru, tr, ar, fr, de };
export const DEFAULT_LANGUAGE: LanguageCode = "uz";

export function isLanguage(value: unknown): value is LanguageCode {
  return typeof value === "string" && value in DICTIONARIES;
}

export function detectBrowserLanguage(): LanguageCode {
  for (const lang of navigator.languages ?? [navigator.language]) {
    const code = lang.slice(0, 2).toLowerCase();
    if (isLanguage(code)) return code;
  }
  return DEFAULT_LANGUAGE;
}

export type TFunction = (key: TranslationKey, vars?: Record<string, string | number>) => string;

export function makeT(lang: LanguageCode): TFunction {
  const dict = DICTIONARIES[lang] ?? en;
  return (key, vars) => {
    let text = dict[key] ?? en[key] ?? key;
    if (vars) for (const [k, v] of Object.entries(vars)) text = text.split(`{${k}}`).join(String(v));
    return text;
  };
}

export function applyLanguage(lang: LanguageCode) {
  const meta = LANGUAGES.find((l) => l.code === lang);
  document.documentElement.lang = lang;
  document.documentElement.dir = meta?.dir ?? "ltr";
}

export function formatDate(value: string | null | undefined, lang: LanguageCode, withTime = false) {
  if (!value) return "—";
  const locale = lang === "uz" ? "uz-Latn-UZ" : lang;
  try {
    return new Intl.DateTimeFormat(locale, withTime ? { dateStyle: "medium", timeStyle: "short" } : { dateStyle: "medium" }).format(new Date(value));
  } catch {
    return new Date(value).toLocaleDateString();
  }
}

export function formatDuration(totalSeconds: number) {
  const s = Math.max(0, Math.round(totalSeconds));
  const m = Math.floor(s / 60);
  const h = Math.floor(m / 60);
  const pad = (n: number) => String(n).padStart(2, "0");
  return h ? `${h}:${pad(m % 60)}:${pad(s % 60)}` : `${m}:${pad(s % 60)}`;
}
