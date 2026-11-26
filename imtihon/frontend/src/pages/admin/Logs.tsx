import { useState } from "react";
import { ErrorState, Input, Loading, PageHeader, Pagination, Table } from "../../components/ui";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useAsync, useDebounced } from "../../hooks/useAsync";
import { formatDate } from "../../i18n";
import { adminApi } from "../../services/endpoints";

export default function AdminLogs() {
  const { t, language } = usePreferences();
  const [search, setSearch] = useState("");
  const [action, setAction] = useState("");
  const [page, setPage] = useState(1);
  const q = useDebounced(search);
  const a = useDebounced(action);
  const { data, loading, error, reload } = useAsync(() => adminApi.logs({ search: q, action: a, page }), [q, a, page]);
  return (
    <div>
      <PageHeader title={t("nav.logs")} />
      <div className="mb-4 grid gap-3 sm:grid-cols-2">
        <Input placeholder={t("common.search")} value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
        <Input placeholder={`${t("admin.action")} (auth., quiz., admin.)`} value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }} />
      </div>
      {loading ? <Loading /> : error ? <ErrorState message={error} onRetry={reload} /> : data && (
        <>
          <Table head={[t("common.date"), t("admin.actor"), t("admin.action"), t("admin.target"), t("admin.ip")]}>
            {data.results.map((log) => (
              <tr key={log.id}>
                <td className="whitespace-nowrap px-3 py-2 text-muted">{formatDate(log.created_at, language, true)}</td>
                <td className="px-3 py-2 text-text">{log.actor_email ?? "—"}</td>
                <td className="px-3 py-2 font-mono text-xs text-accent">{log.action}</td>
                <td className="px-3 py-2 text-xs text-muted">
                  {log.target_type && `${log.target_type}#${log.target_id}`}
                  {Object.keys(log.metadata).length > 0 && <div className="font-mono">{JSON.stringify(log.metadata).slice(0, 120)}</div>}
                </td>
                <td className="px-3 py-2 font-mono text-xs text-muted">{log.ip_address ?? ""}</td>
              </tr>
            ))}
          </Table>
          <Pagination page={page} count={data.count} pageSize={20} onPage={setPage} />
        </>
      )}
    </div>
  );
}
