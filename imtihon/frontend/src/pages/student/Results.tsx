import { useState } from "react";
import { Link } from "react-router-dom";
import { LineChart, RatioBars } from "../../components/ui/Charts";
import { Badge, Card, ErrorState, Loading, PageHeader, Pagination, StatCard, Table } from "../../components/ui";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useAsync } from "../../hooks/useAsync";
import { formatDate, formatDuration, type TranslationKey } from "../../i18n";
import { resultApi } from "../../services/endpoints";

export default function Results() {
  const { t, language } = usePreferences();
  const [page, setPage] = useState(1);
  const summary = useAsync(() => resultApi.summary(), []);
  const progress = useAsync(() => resultApi.progress(), []);
  const list = useAsync(() => resultApi.list({ page }), [page]);
  if (summary.loading || progress.loading) return <Loading />;
  if (summary.error || !summary.data) return <ErrorState message={summary.error ?? ""} onRetry={summary.reload} />;
  const s = summary.data;
  return (
    <div className="space-y-6">
      <PageHeader title={t("nav.results")} />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label={t("dash.avg_score")} value={`${s.average_percentage}%`} />
        <StatCard label={t("dash.best_score")} value={`${s.best_percentage}%`} />
        <StatCard label={t("dash.correct_answers")} value={s.correct_answers} hint={`${t("play.incorrect")}: ${s.incorrect_answers} · ${t("play.unanswered")}: ${s.unanswered}`} />
        <StatCard label={t("play.time_spent")} value={formatDuration(s.time_spent_seconds)} hint={`${t("dash.completion_rate")}: ${s.completion_rate}%`} />
      </div>
      <Card title={t("dash.progress")}>
        <LineChart data={(progress.data?.series ?? []).map((p) => ({ label: p.date, value: p.average_percentage }))} unit="%" max={100} />
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title={t("dash.by_difficulty")}>
          <RatioBars rows={(progress.data?.by_difficulty ?? []).map((r) => ({ label: t(`question.difficulty.${r.difficulty}` as TranslationKey), correct: r.correct, total: r.total }))} />
        </Card>
        <Card title={t("dash.by_topic")}>
          <RatioBars rows={(progress.data?.by_topic ?? []).map((r) => ({ label: r.topic, correct: r.correct, total: r.total }))} />
        </Card>
      </div>
      <Card title={t("dash.recent_results")}>
        {list.data && (
          <>
            <Table head={[t("common.title"), t("common.date"), t("common.score"), t("play.time_spent"), ""]}>
              {list.data.results.map((r) => (
                <tr key={r.id}>
                  <td className="px-3 py-2.5 font-medium text-text">{r.quiz_title}</td>
                  <td className="px-3 py-2.5 text-muted">{formatDate(r.created_at, language, true)}</td>
                  <td className="px-3 py-2.5"><Badge tone={r.passed ? "success" : "danger"}>{r.percentage}%</Badge></td>
                  <td className="px-3 py-2.5 tabular-nums text-muted">{formatDuration(r.time_spent_seconds)}</td>
                  <td className="px-3 py-2.5 text-end"><Link className="text-accent hover:underline" to={`/attempts/${r.attempt}/result`}>{t("play.review")}</Link></td>
                </tr>
              ))}
            </Table>
            <Pagination page={page} count={list.data.count} pageSize={20} onPage={setPage} />
          </>
        )}
      </Card>
    </div>
  );
}
