import { Card, ErrorState, Loading, PageHeader, Select, Toggle } from "../../components/ui";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useToast } from "../../contexts/ToastContext";
import { useAsync } from "../../hooks/useAsync";
import { LANGUAGES, type TranslationKey } from "../../i18n";
import { errorMessage } from "../../services/api";
import { adminApi } from "../../services/endpoints";
import { THEMES } from "../../themes/themes";

export default function AdminSettings() {
  const { t } = usePreferences();
  const toast = useToast();
  const { data, setData, loading, error, reload } = useAsync(() => adminApi.settings(), []);

  const save = async (key: string, value: unknown) => {
    try {
      setData(await adminApi.updateSettings({ [key]: value }));
      toast.success(t("common.saved"));
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  if (loading) return <Loading />;
  if (error || !data) return <ErrorState message={error ?? ""} onRetry={reload} />;
  const value = (key: string) => data.find((s) => s.key === key)?.value?.value;
  const label = (key: string) => t(`admin.setting.${key}` as TranslationKey);

  return (
    <div className="space-y-6">
      <PageHeader title={t("nav.platform_settings")} />
      <Card>
        <div className="max-w-xl space-y-3">
          {["allow_creator_signup", "require_quiz_moderation", "maintenance_mode"].map((key) => (
            <Toggle key={key} checked={Boolean(value(key))} onChange={(v) => save(key, v)} label={label(key)} />
          ))}
          <Select label={label("default_language")} value={String(value("default_language") ?? "uz")} onChange={(e) => save("default_language", e.target.value)}>
            {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
          </Select>
          <Select label={label("default_theme")} value={String(value("default_theme") ?? "midnight")} onChange={(e) => save("default_theme", e.target.value)}>
            {THEMES.map((th) => <option key={th.id} value={th.id}>{t(th.labelKey as TranslationKey)}</option>)}
          </Select>
        </div>
      </Card>
    </div>
  );
}
