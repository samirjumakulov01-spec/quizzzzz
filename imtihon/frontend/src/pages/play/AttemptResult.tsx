import axios from "axios";
import { Link, useParams } from "react-router-dom";
import { Badge, Button, Card, cx, ErrorState, Loading, PageHeader, StatCard } from "../../components/ui";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useAsync } from "../../hooks/useAsync";
import { formatDuration } from "../../i18n";
import { attemptApi, resultApi } from "../../services/endpoints";

export default function AttemptResult() {
  const { id } = useParams();
  const attemptId = Number(id);
  const { t } = usePreferences();
  const review = useAsync(async () => {
    try {
      return { ok: true as const, ...(await attemptApi.review(attemptId)) };
    } catch (err) {
      if (axios.isAxiosError(err) && err.response?.status === 403) return { ok: false as const };
      throw err;
    }
  }, [attemptId]);
  const attempt = useAsync(() => attemptApi.get(attemptId), [attemptId]);
  const result = useAsync(
    () => (attempt.data?.result_id ? resultApi.list({ attempt: attemptId }).then((r) => r.results[0] ?? null) : Promise.resolve(null)),
    [attempt.data?.result_id],
  );

  if (attempt.loading || review.loading) return <Loading />;
  if (attempt.error || !attempt.data) return <ErrorState message={attempt.error ?? ""} onRetry={attempt.reload} />;
  const a = attempt.data;
  const r = result.data;
  const pct = a.max_score ? Math.round((a.score / a.max_score) * 1000) / 10 : 0;

  return (
    <div className="space-y-6">
      <PageHeader
        title={t("play.result")}
        subtitle={a.quiz_title}
        actions={<Link to={`/quizzes/${a.quiz}`}><Button>{t("play.try_again")}</Button></Link>}
      />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label={t("common.score")} value={`${pct}%`} hint={`${a.score} / ${a.max_score}`} />
        <StatCard label={t("play.correct")} value={r?.correct_count ?? "—"} />
        <StatCard label={t("play.incorrect")} value={r?.incorrect_count ?? "—"} hint={`${t("play.unanswered")}: ${r?.unanswered_count ?? "—"}`} />
        <StatCard label={t("play.time_spent")} value={r ? formatDuration(r.time_spent_seconds) : "—"}
          hint={r && <Badge tone={r.passed ? "success" : "danger"}>{r.passed ? t("play.passed") : t("play.failed")}</Badge>} />
      </div>
      <Card title={t("play.review")}>
        {!review.data?.ok ? (
          <p className="text-sm text-muted">{t("play.review_disabled")}</p>
        ) : (
          <ol className="space-y-4">
            {review.data.items.map((item) => (
              <li key={item.id} className="rounded-2xl border border-border p-4">
                <div className="mb-3 flex items-start justify-between gap-3">
                  <p className="whitespace-pre-line font-medium text-text">{item.order + 1}. {item.text}</p>
                  <Badge tone={item.status === "correct" ? "success" : item.status === "incorrect" ? "danger" : "neutral"}>
                    {t(item.status === "correct" ? "play.correct" : item.status === "incorrect" ? "play.incorrect" : "play.unanswered")}
                  </Badge>
                </div>
                <ul className="grid gap-2 sm:grid-cols-2">
                  {item.options.map((o) => {
                    const picked = item.selected.includes(o.id);
                    return (
                      <li key={o.id} className={cx(
                        "rounded-xl border px-3 py-2 text-sm",
                        o.is_correct ? "border-success/50 bg-success/10 text-text" : picked ? "border-danger/50 bg-danger/10 text-text" : "border-border text-muted",
                      )}>
                        {o.is_correct ? "✓ " : picked ? "✗ " : ""}{o.text}
                        {picked && <span className="ms-2 text-xs text-muted">({t("play.your_answer")})</span>}
                      </li>
                    );
                  })}
                </ul>
                {item.explanation && <p className="mt-3 rounded-xl bg-surface-2 px-3 py-2 text-sm text-muted">{item.explanation}</p>}
              </li>
            ))}
          </ol>
        )}
      </Card>
    </div>
  );
}
