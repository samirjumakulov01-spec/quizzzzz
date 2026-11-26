import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { cx } from "../components/ui";
import { useAuth } from "../contexts/AuthContext";
import { usePreferences } from "../contexts/PreferencesContext";
import { LANGUAGES, type TranslationKey } from "../i18n";
import { notificationApi } from "../services/endpoints";
import { THEMES } from "../themes/themes";
import type { Role } from "../types";

interface NavItem {
  to: string;
  key: TranslationKey;
  icon: string;
  roles?: Role[];
}

const SECTIONS: { key: TranslationKey; roles?: Role[]; items: NavItem[] }[] = [
  {
    key: "nav.section.learn",
    items: [
      { to: "/dashboard", key: "nav.dashboard", icon: "◧" },
      { to: "/quizzes", key: "nav.browse", icon: "▦" },
      { to: "/assigned", key: "nav.assigned", icon: "✎" },
      { to: "/attempts", key: "nav.attempts", icon: "↻" },
      { to: "/results", key: "nav.results", icon: "◔" },
      { to: "/achievements", key: "nav.achievements", icon: "★" },
      { to: "/multiplayer", key: "nav.multiplayer", icon: "⚑" },
    ],
  },
  {
    key: "nav.section.create",
    roles: ["creator", "admin"],
    items: [
      { to: "/creator/quizzes", key: "nav.my_quizzes", icon: "▤" },
      { to: "/creator/bank", key: "nav.question_bank", icon: "▥" },
      { to: "/creator/ai", key: "nav.ai", icon: "✦" },
      { to: "/creator/analytics", key: "nav.analytics", icon: "▲" },
    ],
  },
  {
    key: "nav.section.admin",
    roles: ["admin"],
    items: [
      { to: "/admin", key: "nav.dashboard", icon: "◉" },
      { to: "/admin/users", key: "nav.users", icon: "☺" },
      { to: "/admin/quizzes", key: "nav.moderation", icon: "⚖" },
      { to: "/admin/categories", key: "nav.categories", icon: "#" },
      { to: "/admin/settings", key: "nav.platform_settings", icon: "⚙" },
      { to: "/admin/logs", key: "nav.logs", icon: "≡" },
      { to: "/admin/reports", key: "nav.reports", icon: "⇩" },
    ],
  },
];

export default function AppLayout() {
  const { user, logout, hasRole } = useAuth();
  const { t, language, setLanguage, theme, setTheme } = usePreferences();
  const [open, setOpen] = useState(false);
  const [unread, setUnread] = useState(0);
  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => setOpen(false), [location.pathname]);
  useEffect(() => {
    let alive = true;
    const load = () => notificationApi.unread().then((n) => alive && setUnread(n)).catch(() => undefined);
    load();
    const id = window.setInterval(load, 60_000);
    return () => {
      alive = false;
      window.clearInterval(id);
    };
  }, [location.pathname]);

  const sidebar = (
    <nav className="flex h-full flex-col gap-6 overflow-y-auto p-4">
      <Link to="/dashboard" className="flex items-center gap-2 px-2">
        <span className="grid h-9 w-9 place-items-center rounded-xl bg-accent font-black text-on-accent">I</span>
        <span>
          <span className="block text-lg font-bold tracking-tight text-text">{t("app.name")}</span>
          <span className="block text-[11px] text-muted">{t("app.tagline")}</span>
        </span>
      </Link>
      {SECTIONS.filter((s) => !s.roles || hasRole(...s.roles)).map((section) => (
        <div key={section.key}>
          <div className="mb-1 px-2 text-[11px] font-semibold uppercase tracking-wider text-muted">{t(section.key)}</div>
          <ul className="space-y-0.5">
            {section.items.map((item) => (
              <li key={item.to}>
                <NavLink
                  to={item.to}
                  end={item.to === "/admin"}
                  className={({ isActive }) =>
                    cx(
                      "flex items-center gap-3 rounded-xl px-3 py-2 text-sm transition",
                      isActive ? "bg-accent-soft font-medium text-accent" : "text-muted hover:bg-surface-2 hover:text-text",
                    )
                  }
                >
                  <span className="w-4 text-center" aria-hidden>
                    {item.icon}
                  </span>
                  {t(item.key)}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  );

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 border-e border-border bg-surface lg:block">{sidebar}</aside>
      {open && (
        <div className="fixed inset-0 z-40 bg-black/50 lg:hidden" onClick={() => setOpen(false)}>
          <aside className="h-full w-72 max-w-[85vw] bg-surface" onClick={(e) => e.stopPropagation()}>
            {sidebar}
          </aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center gap-2 border-b border-border bg-bg/85 px-4 backdrop-blur sm:px-6">
          <button className="rounded-lg p-2 text-text hover:bg-surface-2 lg:hidden" onClick={() => setOpen(true)} aria-label="menu">
            ☰
          </button>
          <div className="flex-1" />
          <select
            aria-label={t("common.language")}
            value={language}
            onChange={(e) => setLanguage(e.target.value as typeof language)}
            className="h-9 rounded-lg border border-border bg-surface-2 px-2 text-sm text-text"
          >
            {LANGUAGES.map((l) => (
              <option key={l.code} value={l.code}>
                {l.label}
              </option>
            ))}
          </select>
          <select
            aria-label={t("common.theme")}
            value={theme}
            onChange={(e) => setTheme(e.target.value as typeof theme)}
            className="hidden h-9 rounded-lg border border-border bg-surface-2 px-2 text-sm text-text sm:block"
          >
            {THEMES.map((th) => (
              <option key={th.id} value={th.id}>
                {t(th.labelKey as TranslationKey)}
              </option>
            ))}
          </select>
          <Link to="/notifications" className="relative rounded-lg p-2 text-text hover:bg-surface-2" aria-label={t("nav.notifications")}>
            🔔
            {unread > 0 && (
              <span className="absolute -end-0.5 -top-0.5 min-w-5 rounded-full bg-danger px-1 text-center text-[10px] font-bold text-white">
                {unread > 99 ? "99+" : unread}
              </span>
            )}
          </Link>
          <div className="group relative">
            <button className="flex items-center gap-2 rounded-xl px-2 py-1 hover:bg-surface-2">
              <span className="grid h-8 w-8 place-items-center rounded-full bg-accent-soft text-sm font-bold text-accent">
                {(user?.profile.full_name || user?.username || "?").slice(0, 1).toUpperCase()}
              </span>
              <span className="hidden text-start sm:block">
                <span className="block text-sm font-medium leading-tight text-text">{user?.profile.full_name || user?.username}</span>
                <span className="block text-[11px] leading-tight text-muted">{user && t(`role.${user.role}` as TranslationKey)}</span>
              </span>
            </button>
            <div className="invisible absolute end-0 top-full z-40 w-48 rounded-xl border border-border bg-surface p-1 opacity-0 shadow-xl transition group-focus-within:visible group-focus-within:opacity-100 group-hover:visible group-hover:opacity-100">
              <Link to="/settings" className="block rounded-lg px-3 py-2 text-sm text-text hover:bg-surface-2">
                {t("nav.settings")}
              </Link>
              <button
                className="block w-full rounded-lg px-3 py-2 text-start text-sm text-danger hover:bg-surface-2"
                onClick={async () => {
                  await logout();
                  navigate("/login");
                }}
              >
                {t("nav.logout")}
              </button>
            </div>
          </div>
        </header>
        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:py-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
