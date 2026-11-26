import { Link } from "react-router-dom";
import { BarChart } from "../components/ui/Charts";
import { Card, ErrorState, Loading, PageHeader, StatCard } from "../components/ui";
import { useT } from "../contexts/PreferencesContext";
import { useAsync } from "../hooks/useAsync";
import type { TranslationKey } from "../i18n";
import { dashboardApi } from "../services/endpoints";

interface AdminData {
  users: number;
  active_users: number;
  new_users_week: number;
  roles: Record<string, number>;
  quizzes: number;
  published_quizzes: number;
  pending_moderation: number;
  questions: number;
  attempts: number;
  attempts_week: number;
  completed_attempts: number;
  average_percentage: number;
  rooms_live: number;
  signups: { date: string; count: number }[];
  attempts_daily: { date: string; count: number }[];
}

export default function AdminDashboard() {
  const t = useT();
  const { data, loading, error, reload } = useAsync(() => dashboardApi.admin() as unknown as Promise<AdminData>, []);
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState message={error ?? t("common.error")} onRetry={reload} />;
  return (
    <div className="space-y-6">
      <PageHeader title={`${t("nav.section.admin")} · ${t("nav.dashboard")}`} />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label={t("dash.users")} value={data.users} hint={`${t("dash.new_users")}: ${data.new_users_week}`} />
        <StatCard label={t("dash.my_quizzes")} value={data.quizzes} hint={`${t("dash.published")}: ${data.published_quizzes}`} />
        <StatCard label={t("dash.attempts")} value={data.attempts} hint={`7d: ${data.attempts_week}`} />
        <StatCard label={t("dash.avg_score")} value={`${data.average_percentage}%`} />
        <StatCard label={t("common.questions")} value={data.questions} />
        <StatCard label={t("dash.pending")} value={<Link to="/admin/quizzes?moderation_status=pending" className="hover:text-accent">{data.pending_moderation}</Link>} />
        <StatCard label={t("dash.live_rooms")} value={data.rooms_live} />
        <StatCard
          label={t("admin.role")}
          value={data.users}
          hint={Object.entries(data.roles).map(([r, n]) => `${t(`role.${r}` as TranslationKey)}: ${n}`).join(" · ")}
        />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title={t("dash.signups")}>
          <BarChart data={data.signups.map((d) => ({ label: d.date, value: d.count }))} />
        </Card>
        <Card title={t("dash.attempts_daily")}>
          <BarChart data={data.attempts_daily.map((d) => ({ label: d.date, value: d.count }))} />
        </Card>
      </div>
    </div>
  );
}
