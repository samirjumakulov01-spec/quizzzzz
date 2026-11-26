import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Button, Card, cx, Input, PageHeader, Tabs, Textarea, Toggle } from "../components/ui";
import { useAuth } from "../contexts/AuthContext";
import { usePreferences } from "../contexts/PreferencesContext";
import { useToast } from "../contexts/ToastContext";
import { LANGUAGES, type TranslationKey } from "../i18n";
import { errorMessage, tokenStore } from "../services/api";
import { authApi } from "../services/endpoints";
import { THEMES } from "../themes/themes";

export default function Settings() {
  const { t, language, setLanguage, theme, setTheme } = usePreferences();
  const { user, setUser, logout } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const [tab, setTab] = useState<"profile" | "preferences" | "security">("profile");
  const [profile, setProfile] = useState({ username: "", full_name: "", bio: "", organization: "" });
  const [prefs, setPrefs] = useState({ email_notifications: true, sound_effects: true });
  const [pw, setPw] = useState({ old: "", next: "" });
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!user) return;
    setProfile({ username: user.username, full_name: user.profile.full_name, bio: user.profile.bio, organization: user.profile.organization });
    setPrefs({ email_notifications: user.preferences.email_notifications, sound_effects: user.preferences.sound_effects });
  }, [user]);

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    try {
      await fn();
      toast.success(t("common.saved"));
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  const saveProfile = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => setUser(await authApi.updateMe(profile)));
  };
  const savePref = (patch: Partial<typeof prefs>) => {
    setPrefs((p) => ({ ...p, ...patch }));
    void run(async () => {
      await authApi.updatePreferences(patch);
    });
  };
  const changePassword = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => {
      const tokens = await authApi.changePassword(pw.old, pw.next);
      tokenStore.set(tokens.access, tokens.refresh);
      setPw({ old: "", next: "" });
    });
  };
  const deactivate = async () => {
    const password = window.prompt(t("settings.deactivate_confirm"));
    if (!password) return;
    try {
      await authApi.deactivate(password);
      await logout();
      navigate("/login");
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };
  const avatar = (file: File | undefined) => file && run(async () => setUser(await authApi.uploadAvatar(file)));

  return (
    <div>
      <PageHeader title={t("nav.settings")} />
      <Tabs value={tab} onChange={setTab} items={[
        { value: "profile", label: t("settings.profile") },
        { value: "preferences", label: t("settings.preferences") },
        { value: "security", label: t("settings.security") },
      ]} />
      {tab === "profile" && (
        <Card>
          <form onSubmit={saveProfile} className="grid max-w-2xl gap-4 sm:grid-cols-2">
            <div className="flex items-center gap-4 sm:col-span-2">
              {user?.profile.avatar ? (
                <img src={user.profile.avatar} alt="" className="h-16 w-16 rounded-full object-cover" />
              ) : (
                <span className="grid h-16 w-16 place-items-center rounded-full bg-accent-soft text-2xl font-bold text-accent">{user?.username.slice(0, 1).toUpperCase()}</span>
              )}
              <input type="file" accept="image/*" className="text-xs text-muted" onChange={(e) => avatar(e.target.files?.[0])} />
            </div>
            <Input label={t("auth.full_name")} value={profile.full_name} onChange={(e) => setProfile({ ...profile, full_name: e.target.value })} />
            <Input label={t("auth.username")} value={profile.username} onChange={(e) => setProfile({ ...profile, username: e.target.value })} />
            <Input label={t("auth.email")} value={user?.email ?? ""} disabled />
            <Input label={t("settings.organization")} value={profile.organization} onChange={(e) => setProfile({ ...profile, organization: e.target.value })} />
            <Textarea label={t("settings.bio")} value={profile.bio} onChange={(e) => setProfile({ ...profile, bio: e.target.value })} className="sm:col-span-2" />
            <div><Button type="submit" loading={busy}>{t("common.save")}</Button></div>
          </form>
        </Card>
      )}
      {tab === "preferences" && (
        <div className="space-y-6">
          <Card title={t("common.language")}>
            <div className="flex flex-wrap gap-2">
              {LANGUAGES.map((l) => (
                <button key={l.code} onClick={() => setLanguage(l.code)} dir={l.dir}
                  className={cx("rounded-xl border px-4 py-2 text-sm", language === l.code ? "border-accent bg-accent-soft text-accent" : "border-border text-text hover:border-accent/50")}>
                  {l.label}
                </button>
              ))}
            </div>
          </Card>
          <Card title={t("common.theme")}>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
              {THEMES.map((th) => (
                <button key={th.id} onClick={() => setTheme(th.id)} aria-pressed={theme === th.id}
                  className={cx("overflow-hidden rounded-2xl border-2 text-start transition", theme === th.id ? "border-accent" : "border-border hover:border-accent/50")}>
                  <div className="flex h-16" style={{ background: th.swatch[0] }}>
                    <div className="m-2 flex-1 rounded-lg" style={{ background: th.swatch[1] }}>
                      <div className="m-2 h-2 w-8 rounded-full" style={{ background: th.swatch[2] }} />
                    </div>
                  </div>
                  <div className="bg-surface px-3 py-2 text-xs font-medium text-text">{t(th.labelKey as TranslationKey)}</div>
                </button>
              ))}
            </div>
          </Card>
          <Card>
            <div className="max-w-md">
              <Toggle checked={prefs.email_notifications} onChange={(v) => savePref({ email_notifications: v })} label={t("settings.email_notifications")} />
              <Toggle checked={prefs.sound_effects} onChange={(v) => savePref({ sound_effects: v })} label={t("settings.sound")} />
            </div>
          </Card>
        </div>
      )}
      {tab === "security" && (
        <div className="space-y-6">
          <Card title={t("settings.change_password")}>
            <form onSubmit={changePassword} className="grid max-w-md gap-4">
              <Input type="password" label={t("settings.current_password")} required value={pw.old} onChange={(e) => setPw({ ...pw, old: e.target.value })} autoComplete="current-password" />
              <Input type="password" label={t("auth.new_password")} required minLength={8} value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })}
                autoComplete="new-password" hint={t("auth.password_hint")} />
              <div><Button type="submit" loading={busy}>{t("common.save")}</Button></div>
            </form>
          </Card>
          <Card title={t("settings.deactivate")}>
            <Button variant="danger" onClick={deactivate}>{t("settings.deactivate")}</Button>
          </Card>
        </div>
      )}
    </div>
  );
}
