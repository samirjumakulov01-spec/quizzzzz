import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { applyLanguage, detectBrowserLanguage, isLanguage, makeT, type TFunction } from "../i18n";
import { setApiLanguage } from "../services/api";
import { applyTheme, DEFAULT_THEME, isThemeId, type ThemeId } from "../themes/themes";
import type { LanguageCode } from "../types";

interface PreferencesValue {
  language: LanguageCode;
  theme: ThemeId;
  t: TFunction;
  dir: "ltr" | "rtl";
  /** Changes the UI immediately; the AuthContext persists it to the backend when logged in. */
  setLanguage: (lang: LanguageCode) => void;
  setTheme: (theme: ThemeId) => void;
  /** Apply values loaded from the server without triggering a save. */
  hydrate: (prefs: { language?: string; theme?: string }) => void;
  registerPersist: (fn: ((p: { language?: LanguageCode; theme?: ThemeId }) => void) | null) => void;
}

const PreferencesContext = createContext<PreferencesValue | null>(null);
const LS_LANG = "imtihon.language";
const LS_THEME = "imtihon.theme";

export function PreferencesProvider({ children }: { children: ReactNode }) {
  const [language, setLang] = useState<LanguageCode>(() => {
    const saved = localStorage.getItem(LS_LANG);
    return isLanguage(saved) ? saved : detectBrowserLanguage();
  });
  const [theme, setThemeState] = useState<ThemeId>(() => {
    const saved = localStorage.getItem(LS_THEME);
    return isThemeId(saved) ? saved : DEFAULT_THEME;
  });
  const [persist, setPersist] = useState<((p: { language?: LanguageCode; theme?: ThemeId }) => void) | null>(null);

  useEffect(() => {
    applyLanguage(language);
    setApiLanguage(language);
    localStorage.setItem(LS_LANG, language);
  }, [language]);

  useEffect(() => {
    applyTheme(theme);
    localStorage.setItem(LS_THEME, theme);
  }, [theme]);

  const setLanguage = useCallback(
    (lang: LanguageCode) => {
      setLang(lang);
      persist?.({ language: lang });
    },
    [persist],
  );
  const setTheme = useCallback(
    (id: ThemeId) => {
      setThemeState(id);
      persist?.({ theme: id });
    },
    [persist],
  );
  const hydrate = useCallback((prefs: { language?: string; theme?: string }) => {
    if (isLanguage(prefs.language)) setLang(prefs.language);
    if (isThemeId(prefs.theme)) setThemeState(prefs.theme);
  }, []);
  const registerPersist = useCallback((fn: ((p: { language?: LanguageCode; theme?: ThemeId }) => void) | null) => {
    setPersist(() => fn);
  }, []);

  const value = useMemo<PreferencesValue>(
    () => ({
      language,
      theme,
      t: makeT(language),
      dir: language === "ar" ? "rtl" : "ltr",
      setLanguage,
      setTheme,
      hydrate,
      registerPersist,
    }),
    [language, theme, setLanguage, setTheme, hydrate, registerPersist],
  );
  return <PreferencesContext.Provider value={value}>{children}</PreferencesContext.Provider>;
}

export function usePreferences() {
  const ctx = useContext(PreferencesContext);
  if (!ctx) throw new Error("usePreferences must be used inside PreferencesProvider");
  return ctx;
}

export function useT() {
  return usePreferences().t;
}
