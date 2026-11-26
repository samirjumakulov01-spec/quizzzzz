import { Link } from "react-router-dom";
import { Badge, Button, EmptyState, ErrorState, Loading, PageHeader } from "../../components/ui";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useAsync } from "../../hooks/useAsync";
import { formatDate } from "../../i18n";
import { quizApi } from "../../services/endpoints";

export default function Assigned() {
  const { t, language } = usePreferences();
  const { data, loading, error, reload } = useAsync(() => quizApi.myAssignments(), []);
  return (
    <div>
      <PageHeader title={t("nav.assigned")} />
      {loading ? <Loading /> : error ? <ErrorState message={error} onRetry={reload} /> : !data?.results.length ? (
        <EmptyState title={t("common.empty")} />
      ) : (
        <ul className="space-y-3">
          {data.results.map((a) => (
            <li key={a.id} className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-border bg-surface p-4">
              <div>
                <div className="font-semibold text-text">{a.quiz_title}</div>
                {a.note && <div className="text-sm text-muted">{a.note}</div>}
              </div>
              <div className="flex items-center gap-3">
                {a.due_at && <Badge tone="warning">{formatDate(a.due_at, language, true)}</Badge>}
                <Link to={`/quizzes/${a.quiz}`}><Button size="sm">{t("quiz.start")}</Button></Link>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
