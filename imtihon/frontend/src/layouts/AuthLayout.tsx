import type { ReactNode } from "react";
import { usePreferences } from "../contexts/PreferencesContext";
import { LANGUAGES, type TranslationKey } from "../i18n";
import { THEMES } from "../themes/themes";

export default function AuthLayout({ title, children }: { title: ReactNode; children: ReactNode }) {
  const { t, language, setLanguage, theme, setTheme } = usePreferences();
  return (
    <div className="flex min-h-screen flex-col">
      <div className="flex justify-end gap-2 p-4">
        <select value={language} onChange={(e) => setLanguage(e.target.value as typeof language)} aria-label={t("common.language")}
          className="h-9 rounded-lg border border-border bg-surface-2 px-2 text-sm text-text">
          {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
        </select>
        <select value={theme} onChange={(e) => setTheme(e.target.value as typeof theme)} aria-label={t("common.theme")}
          className="h-9 rounded-lg border border-border bg-surface-2 px-2 text-sm text-text">
          {THEMES.map((th) => <option key={th.id} value={th.id}>{t(th.labelKey as TranslationKey)}</option>)}
        </select>
      </div>
      <div className="flex flex-1 items-center justify-center px-4 pb-16">
        <div className="w-full max-w-md">
          <div className="mb-8 text-center">
            <div className="mx-auto mb-3 grid h-14 w-14 place-items-center rounded-2xl bg-accent text-2xl font-black text-on-accent shadow-lg">I</div>
            <h1 className="text-3xl font-bold tracking-tight text-text">{t("app.name")}</h1>
            <p className="mt-1 text-sm text-muted">{t("app.tagline")}</p>
          </div>
          <div className="rounded-2xl border border-border bg-surface p-6 shadow-xl">
            <h2 className="mb-5 text-xl font-semibold text-text">{title}</h2>
            {children}
          </div>
        </div>
      </div>
    </div>
  );
}
