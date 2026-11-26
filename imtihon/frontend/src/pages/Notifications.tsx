import { useState } from "react";
import { Button, cx, EmptyState, ErrorState, Loading, PageHeader, Pagination } from "../components/ui";
import { usePreferences } from "../contexts/PreferencesContext";
import { useAsync } from "../hooks/useAsync";
import { formatDate } from "../i18n";
import { notificationApi } from "../services/endpoints";

export default function Notifications() {
  const { t, language } = usePreferences();
  const [page, setPage] = useState(1);
  const { data, loading, error, reload } = useAsync(() => notificationApi.list({ page }), [page]);
  return (
    <div>
      <PageHeader title={t("notif.title")} actions={<Button variant="secondary" onClick={() => notificationApi.readAll().then(reload)}>{t("notif.read_all")}</Button>} />
      {loading ? <Loading /> : error ? <ErrorState message={error} onRetry={reload} /> : !data?.results.length ? (
        <EmptyState title={t("notif.empty")} />
      ) : (
        <>
          <ul className="space-y-2">
            {data.results.map((n) => (
              <li key={n.id} className={cx("flex items-start gap-3 rounded-2xl border p-4", n.is_read ? "border-border bg-surface" : "border-accent/40 bg-accent-soft")}>
                <div className="min-w-0 flex-1">
                  <p className="font-medium text-text">{n.title}</p>
                  {n.message && <p className="text-sm text-muted">{n.message}</p>}
                  <p className="mt-1 text-xs text-muted">{formatDate(n.created_at, language, true)}</p>
                </div>
                {!n.is_read && <Button size="sm" variant="ghost" onClick={() => notificationApi.read(n.id).then(reload)}>✓</Button>}
                <Button size="sm" variant="ghost" onClick={() => notificationApi.remove(n.id).then(reload)} aria-label={t("common.delete")}>✕</Button>
              </li>
            ))}
          </ul>
          <Pagination page={page} count={data.count} pageSize={20} onPage={setPage} />
        </>
      )}
    </div>
  );
}
