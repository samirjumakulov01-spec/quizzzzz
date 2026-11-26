import { useNavigate, useParams } from "react-router-dom";
import { BarChart } from "../../components/ui/Charts";
import { Badge, Card, EmptyState, ErrorState, Loading, PageHeader, Select, StatCard, Table } from "../../components/ui";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useAsync } from "../../hooks/useAsync";
import { formatDate, formatDuration } from "../../i18n";
import { quizApi, resultApi } from "../../services/endpoints";

export default function Analytics() {
  const { quizId } = useParams();
  const navigate = useNavigate();
  const { t, language } = usePreferences();
  const quizzes = useAsync(() => quizApi.list({ mine: 1, page_size: 100 }), []);
  const stats = useAsync(() => (quizId ? resultApi.quizStats(Number(quizId)) : Promise.resolve(null)), [quizId]);

  return (
    <div className="space-y-6">
      <PageHeader
        title={t("nav.analytics")}
        actions={
          <Select value={quizId ?? ""} onChange={(e) => navigate(`/creator/analytics/${e.target.value}`)} aria-label={t("bank.select_quiz")}>
            <option value="" disabled>{t("bank.select_quiz")}</option>
            {quizzes.data?.results.map((q) => <option key={q.id} value={q.id}>{q.title}</option>)}
          </Select>
        }
      />
      {!quizId ? (
        <EmptyState title={t("bank.select_quiz")} />
      ) : stats.loading ? (
        <Loading />
      ) : stats.error || !stats.data ? (
        <ErrorState message={stats.error ?? ""} onRetry={stats.reload} />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatCard label={t("dash.participants")} value={stats.data.participants} hint={`${t("dash.results")}: ${stats.data.results}`} />
            <StatCard label={t("dash.avg_score")} value={`${stats.data.average_percentage}%`} hint={`${t("dash.best_score")}: ${stats.data.best_percentage}%`} />
            <StatCard label={t("dash.pass_rate")} value={`${stats.data.pass_rate}%`} />
            <StatCard label={t("dash.completion_rate")} value={`${stats.data.completion_rate}%`} hint={`${t("play.time_spent")}: ${formatDuration(stats.data.average_time_seconds)}`} />
          </div>
          <Card title={t("dash.distribution")}>
            <BarChart data={stats.data.score_distribution.map((d) => ({ label: `${d.range}%`, value: d.count }))} />
          </Card>
          <Card title={t("dash.question_stats")}>
            <Table head={[t("common.question"), t("dash.correct_rate"), t("play.correct"), t("play.incorrect"), t("play.unanswered"), t("play.time_spent")]}>
              {stats.data.questions.map((q) => (
                <tr key={q.question_id}>
                  <td className="max-w-md px-3 py-2 text-text"><span className="line-clamp-2">{q.text}</span></td>
                  <td className="px-3 py-2">
                    <div className="flex items-center gap-2">
                      <div className="h-2 w-20 rounded-full bg-surface-2"><div className="h-2 rounded-full bg-accent" style={{ width: `${q.correct_rate}%` }} /></div>
                      <span className="tabular-nums text-text">{q.correct_rate}%</span>
                    </div>
                  </td>
                  <td className="px-3 py-2 tabular-nums text-text">{q.correct}</td>
                  <td className="px-3 py-2 tabular-nums text-text">{q.incorrect}</td>
                  <td className="px-3 py-2 tabular-nums text-text">{q.unanswered}</td>
                  <td className="px-3 py-2 tabular-nums text-muted">{q.avg_time_seconds}s</td>
                </tr>
              ))}
            </Table>
          </Card>
          <Card title={t("dash.participant_results")}>
            <Table head={[t("admin.actor"), t("common.date"), t("common.score"), t("play.correct"), t("play.time_spent")]}>
              {stats.data.participants_results.map((r) => (
                <tr key={r.id}>
                  <td className="px-3 py-2"><div className="font-medium text-text">{r.username}</div><div className="text-xs text-muted">{r.email}</div></td>
                  <td className="px-3 py-2 text-muted">{formatDate(r.created_at, language, true)}</td>
                  <td className="px-3 py-2"><Badge tone={r.passed ? "success" : "danger"}>{r.percentage}%</Badge></td>
                  <td className="px-3 py-2 tabular-nums text-text">{r.correct_count} / {r.total_questions}</td>
                  <td className="px-3 py-2 tabular-nums text-muted">{formatDuration(r.time_spent_seconds)}</td>
                </tr>
              ))}
            </Table>
          </Card>
        </>
      )}
    </div>
  );
}
