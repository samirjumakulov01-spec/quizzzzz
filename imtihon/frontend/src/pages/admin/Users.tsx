import { useState } from "react";
import { Badge, Button, ErrorState, Input, Loading, PageHeader, Pagination, Select, Table } from "../../components/ui";
import { useAuth } from "../../contexts/AuthContext";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useToast } from "../../contexts/ToastContext";
import { useAsync, useDebounced } from "../../hooks/useAsync";
import { formatDate } from "../../i18n";
import { errorMessage } from "../../services/api";
import { adminApi } from "../../services/endpoints";
import type { Role } from "../../types";

export default function AdminUsers() {
  const { t, language } = usePreferences();
  const { user: me } = useAuth();
  const toast = useToast();
  const [search, setSearch] = useState("");
  const [role, setRole] = useState("");
  const [page, setPage] = useState(1);
  const q = useDebounced(search);
  const { data, loading, error, reload } = useAsync(() => adminApi.users({ search: q, role, page }), [q, role, page]);

  const update = async (id: number, patch: { role?: Role; is_active?: boolean }) => {
    try {
      await adminApi.updateUser(id, patch);
      toast.success(t("common.saved"));
      void reload();
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  return (
    <div>
      <PageHeader title={t("nav.users")} subtitle={data ? String(data.count) : undefined} />
      <div className="mb-4 grid gap-3 sm:grid-cols-[1fr_200px]">
        <Input placeholder={t("common.search")} value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
        <Select value={role} onChange={(e) => { setRole(e.target.value); setPage(1); }} aria-label={t("admin.role")}>
          <option value="">{t("common.all")}</option>
          {(["student", "creator", "admin"] as const).map((r) => <option key={r} value={r}>{t(`role.${r}`)}</option>)}
        </Select>
      </div>
      {loading ? <Loading /> : error ? <ErrorState message={error} onRetry={reload} /> : data && (
        <>
          <Table head={[t("auth.email"), t("admin.role"), t("common.status"), t("admin.joined"), t("common.actions")]}>
            {data.results.map((u) => (
              <tr key={u.id}>
                <td className="px-3 py-2.5">
                  <div className="font-medium text-text">{u.profile.full_name || u.username}</div>
                  <div className="text-xs text-muted">{u.email}</div>
                </td>
                <td className="px-3 py-2.5">
                  <select
                    className="h-8 rounded-lg border border-border bg-surface-2 px-2 text-sm text-text"
                    value={u.role}
                    disabled={u.id === me?.id}
                    onChange={(e) => update(u.id, { role: e.target.value as Role })}
                    aria-label={t("admin.role")}
                  >
                    {(["student", "creator", "admin"] as const).map((r) => <option key={r} value={r}>{t(`role.${r}`)}</option>)}
                  </select>
                </td>
                <td className="px-3 py-2.5"><Badge tone={u.is_active ? "success" : "danger"}>{u.is_active ? t("admin.active") : "—"}</Badge></td>
                <td className="px-3 py-2.5 text-muted">{formatDate(u.date_joined, language)}</td>
                <td className="px-3 py-2.5">
                  {u.id !== me?.id && (
                    <Button size="sm" variant={u.is_active ? "ghost" : "secondary"} onClick={() => update(u.id, { is_active: !u.is_active })}>
                      {u.is_active ? t("admin.deactivate") : t("admin.activate")}
                    </Button>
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
