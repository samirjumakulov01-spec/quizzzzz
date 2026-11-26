import { Link } from "react-router-dom";
import { LineChart } from "../components/ui/Charts";
import { Badge, Button, Card, EmptyState, ErrorState, Loading, PageHeader, StatCard } from "../components/ui";
import { useAuth } from "../contexts/AuthContext";
import { usePreferences } from "../contexts/PreferencesContext";
import { useAsync } from "../hooks/useAsync";
import { formatDate } from "../i18n";
import { dashboardApi } from "../services/endpoints";
import type { Summary } from "../types";

interface StudentData {
  summary: Summary;
  progress: { date: string; average_percentage: number; count: number }[];
  in_progress: number;
  recent_results: { id: number; quiz: string; quiz_id: number; percentage: number; passed: boolean; created_at: string }[];
  assigned: { id: number; quiz_id: number; quiz: string; due_at: string | null; completed: boolean }[];
  achievements: number;
}

export default function StudentDashboard() {
  const { t, language } = usePreferences();
  const { user } = useAuth();
  const { data, loading, error, reload } = useAsync(() => dashboardApi.student() as unknown as Promise<StudentData>, []);
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState message={error ?? t("common.error")} onRetry={reload} />;
  const s = data.summary;
  return (
    <div className="space-y-6">
      <PageHeader
        title={t("dash.welcome", { name: user?.profile.full_name || user?.username || "" })}
        subtitle={t("dash.continue")}
        actions={<Link to="/quizzes"><Button>{t("nav.browse")}</Button></Link>}
      />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label={t("dash.avg_score")} value={`${s.average_percentage}%`} />
        <StatCard label={t("dash.best_score")} value={`${s.best_percentage}%`} />
        <StatCard label={t("dash.completed")} value={s.total_results} hint={`${t("nav.achievements")}: ${data.achievements}`} />
        <StatCard label={t("dash.completion_rate")} value={`${s.completion_rate}%`} />
      </div>
      <div className="grid gap-6 lg:grid-cols-3">
        <Card title={t("dash.progress")} className="lg:col-span-2">
          <LineChart data={data.progress.map((p) => ({ label: p.date, value: p.average_percentage }))} unit="%" max={100} />
        </Card>
        <Card title={t("dash.assigned")}>
          {data.assigned.length === 0 ? (
            <p className="text-sm text-muted">{t("common.empty")}</p>
          ) : (
            <ul className="space-y-2">
              {data.assigned.map((a) => (
                <li key={a.id} className="flex items-center justify-between gap-2 rounded-xl bg-surface-2 px-3 py-2">
                  <Link to={`/quizzes/${a.quiz_id}`} className="truncate text-sm text-text hover:text-accent">{a.quiz}</Link>
                  {a.completed ? <Badge tone="success">✓</Badge> : a.due_at && <Badge tone="warning">{formatDate(a.due_at, language)}</Badge>}
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
      <Card title={t("dash.recent_results")} actions={<Link to="/results" className="text-sm text-accent hover:underline">{t("nav.results")}</Link>}>
        {data.recent_results.length === 0 ? (
          <EmptyState title={t("common.empty")}><Link to="/quizzes" className="text-accent hover:underline">{t("nav.browse")}</Link></EmptyState>
        ) : (
          <ul className="divide-y divide-border">
            {data.recent_results.map((r) => (
              <li key={r.id} className="flex items-center justify-between gap-3 py-2.5">
                <div className="min-w-0">
                  <Link to={`/quizzes/${r.quiz_id}`} className="block truncate font-medium text-text hover:text-accent">{r.quiz}</Link>
                  <span className="text-xs text-muted">{formatDate(r.created_at, language, true)}</span>
                </div>
                <Badge tone={r.passed ? "success" : "danger"}>{r.percentage}%</Badge>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
