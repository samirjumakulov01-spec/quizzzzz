import { Link } from "react-router-dom";
import { BarChart } from "../components/ui/Charts";
import { Badge, Button, Card, ErrorState, Loading, PageHeader, StatCard } from "../components/ui";
import { useAuth } from "../contexts/AuthContext";
import { usePreferences } from "../contexts/PreferencesContext";
import { useAsync } from "../hooks/useAsync";
import { formatDate } from "../i18n";
import { dashboardApi } from "../services/endpoints";

interface CreatorData {
  quizzes: number;
  published: number;
  drafts: number;
  questions: number;
  results: number;
  participants: number;
  average_percentage: number;
  rooms: number;
  activity: { date: string; count: number }[];
  top_quizzes: { id: number; title: string; results: number }[];
  recent_results: { id: number; quiz: string; user: string; percentage: number; created_at: string }[];
}

export default function CreatorDashboard() {
  const { t, language } = usePreferences();
  const { user } = useAuth();
  const { data, loading, error, reload } = useAsync(() => dashboardApi.creator() as unknown as Promise<CreatorData>, []);
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState message={error ?? t("common.error")} onRetry={reload} />;
  return (
    <div className="space-y-6">
      <PageHeader
        title={t("dash.welcome", { name: user?.profile.full_name || user?.username || "" })}
        actions={
          <>
            <Link to="/creator/bank"><Button variant="secondary">{t("nav.question_bank")}</Button></Link>
            <Link to="/creator/quizzes?new=1"><Button>{t("quiz.new")}</Button></Link>
          </>
        }
      />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label={t("dash.my_quizzes")} value={data.quizzes} hint={`${t("dash.published")}: ${data.published} · ${t("dash.drafts")}: ${data.drafts}`} />
        <StatCard label={t("common.questions")} value={data.questions} />
        <StatCard label={t("dash.participants")} value={data.participants} hint={`${t("dash.results")}: ${data.results}`} />
        <StatCard label={t("dash.avg_score")} value={`${data.average_percentage}%`} />
      </div>
      <div className="grid gap-6 lg:grid-cols-3">
        <Card title={t("dash.activity")} className="lg:col-span-2">
          <BarChart data={data.activity.map((d) => ({ label: d.date, value: d.count }))} />
        </Card>
        <Card title={t("dash.top_quizzes")}>
          {data.top_quizzes.length === 0 ? (
            <p className="text-sm text-muted">{t("common.empty")}</p>
          ) : (
            <ol className="space-y-2">
              {data.top_quizzes.map((q, i) => (
                <li key={q.id} className="flex items-center gap-3">
                  <span className="w-5 text-sm font-bold text-muted">{i + 1}</span>
                  <Link to={`/creator/analytics/${q.id}`} className="min-w-0 flex-1 truncate text-sm text-text hover:text-accent">{q.title}</Link>
                  <Badge tone="accent">{q.results}</Badge>
                </li>
              ))}
            </ol>
          )}
        </Card>
      </div>
      <Card title={t("dash.recent_results")}>
        {data.recent_results.length === 0 ? (
          <p className="text-sm text-muted">{t("common.empty")}</p>
        ) : (
          <ul className="divide-y divide-border">
            {data.recent_results.map((r) => (
              <li key={r.id} className="flex items-center justify-between gap-3 py-2.5 text-sm">
                <span className="min-w-0 truncate"><b className="text-text">{r.user}</b> <span className="text-muted">· {r.quiz}</span></span>
                <span className="flex items-center gap-3">
                  <span className="text-xs text-muted">{formatDate(r.created_at, language, true)}</span>
                  <Badge tone="accent">{r.percentage}%</Badge>
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
