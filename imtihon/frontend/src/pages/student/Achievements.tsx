import { cx, ErrorState, Loading, PageHeader } from "../../components/ui";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useAsync } from "../../hooks/useAsync";
import { formatDate } from "../../i18n";
import { resultApi } from "../../services/endpoints";

const ICONS: Record<string, string> = { flag: "⚑", book: "📘", medal: "🏅", star: "★", zap: "⚡", users: "👥", trophy: "🏆" };

export default function Achievements() {
  const { t, language } = usePreferences();
  const { data, loading, error, reload } = useAsync(() => resultApi.achievements(), []);
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState message={error ?? ""} onRetry={reload} />;
  return (
    <div>
      <PageHeader title={t("nav.achievements")} subtitle={`${data.filter((a) => a.earned).length} / ${data.length}`} />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {data.map((a) => (
          <div key={a.code} className={cx("rounded-2xl border p-5", a.earned ? "border-accent/50 bg-accent-soft" : "border-border bg-surface opacity-60")}>
            <div className="text-3xl" aria-hidden>{ICONS[a.icon] ?? "★"}</div>
            <h3 className="mt-2 font-semibold text-text">{a.name}</h3>
            <p className="text-sm text-muted">{a.description}</p>
            <p className="mt-3 text-xs font-medium text-muted">
              {a.earned ? t("ach.earned", { date: formatDate(a.earned_at, language) }) : t("ach.locked")}
            </p>
          </div>
        ))}
      </div>
    </div>
  );
}
