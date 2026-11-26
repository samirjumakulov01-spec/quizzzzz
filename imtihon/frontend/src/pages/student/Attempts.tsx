import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Button, EmptyState, ErrorState, Loading, PageHeader, Pagination, Table } from "../../components/ui";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useAsync } from "../../hooks/useAsync";
import { formatDate } from "../../i18n";
import { attemptApi } from "../../services/endpoints";

export default function Attempts() {
  const { t, language } = usePreferences();
  const [page, setPage] = useState(1);
  const { data, loading, error, reload } = useAsync(() => attemptApi.list({ page }), [page]);
  return (
    <div>
      <PageHeader title={t("nav.attempts")} />
      {loading ? <Loading /> : error ? <ErrorState message={error} onRetry={reload} /> : !data?.results.length ? (
        <EmptyState title={t("common.empty")}><Link to="/quizzes" className="text-accent">{t("nav.browse")}</Link></EmptyState>
      ) : (
        <>
          <Table head={[t("common.title"), t("common.date"), t("common.status"), t("common.score"), ""]}>
            {data.results.map((a) => (
              <tr key={a.id}>
                <td className="px-3 py-2.5 font-medium text-text">{a.quiz_title}</td>
                <td className="px-3 py-2.5 text-muted">{formatDate(a.started_at, language, true)}</td>
                <td className="px-3 py-2.5">
                  <Badge tone={a.status === "completed" ? "success" : a.status === "in_progress" ? "accent" : "neutral"}>{a.status}</Badge>
                </td>
                <td className="px-3 py-2.5 tabular-nums text-text">{a.score} / {a.max_score}</td>
                <td className="px-3 py-2.5 text-end">
                  {a.status === "in_progress" && a.mode === "solo" ? (
                    <Link to={`/play/${a.id}`}><Button size="sm">{t("play.resume")}</Button></Link>
                  ) : (
                    <Link to={`/attempts/${a.id}/result`}><Button size="sm" variant="secondary">{t("play.review")}</Button></Link>
                  )}
                </td>
              </tr>
            ))}
          </Table>
          <Pagination page={page} count={data.count} pageSize={20} onPage={setPage} />
        </>
      )}
    </div>
  );
}
