export type ThemeId = "midnight" | "light" | "oled" | "cream" | "ocean" | "forest" | "lavender";

export interface ThemeMeta {
  id: ThemeId;
  /** i18n key of the display name */
  labelKey: string;
  dark: boolean;
  /** swatch colors for the picker: background, surface, accent */
  swatch: [string, string, string];
}

export const THEMES: ThemeMeta[] = [
  { id: "midnight", labelKey: "theme.midnight", dark: true, swatch: ["#0b1020", "#1b2440", "#7c8cff"] },
  { id: "light", labelKey: "theme.light", dark: false, swatch: ["#f5f7fb", "#ffffff", "#4353e8"] },
  { id: "oled", labelKey: "theme.oled", dark: true, swatch: ["#000000", "#151515", "#22d3ee"] },
  { id: "cream", labelKey: "theme.cream", dark: false, swatch: ["#f7f1e6", "#fffaf1", "#b5541c"] },
  { id: "ocean", labelKey: "theme.ocean", dark: true, swatch: ["#04202d", "#0b3a50", "#2ec5d3"] },
  { id: "forest", labelKey: "theme.forest", dark: true, swatch: ["#0d1a12", "#1a3023", "#6fd08c"] },
  { id: "lavender", labelKey: "theme.lavender", dark: false, swatch: ["#f4f1fb", "#ebe5f8", "#7a4fd6"] },
];

export const DEFAULT_THEME: ThemeId = "midnight";

export function isThemeId(value: unknown): value is ThemeId {
  return typeof value === "string" && THEMES.some((t) => t.id === value);
}

export function applyTheme(id: ThemeId) {
  document.documentElement.dataset.theme = id;
}
