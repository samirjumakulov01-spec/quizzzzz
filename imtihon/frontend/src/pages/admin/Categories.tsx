import { useState } from "react";
import { Badge, Button, Card, ErrorState, Input, Loading, PageHeader, Table } from "../../components/ui";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useToast } from "../../contexts/ToastContext";
import { useAsync } from "../../hooks/useAsync";
import { errorMessage } from "../../services/api";
import { categoryApi } from "../../services/endpoints";

export default function AdminCategories() {
  const { t } = usePreferences();
  const toast = useToast();
  const { data, loading, error, reload } = useAsync(() => categoryApi.list(), []);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");

  const act = async (fn: () => Promise<unknown>) => {
    try {
      await fn();
      void reload();
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader title={t("nav.categories")} />
      <Card title={t("admin.new_category")}>
        <form className="grid gap-3 sm:grid-cols-[1fr_2fr_auto] sm:items-end"
          onSubmit={(e) => { e.preventDefault(); void act(() => categoryApi.create({ name, description })).then(() => { setName(""); setDescription(""); }); }}>
          <Input label={t("common.title")} required value={name} onChange={(e) => setName(e.target.value)} />
          <Input label={t("common.description")} value={description} onChange={(e) => setDescription(e.target.value)} />
          <Button type="submit">{t("common.create")}</Button>
        </form>
      </Card>
      {loading ? <Loading /> : error ? <ErrorState message={error} onRetry={reload} /> : data && (
        <Table head={[t("common.title"), t("common.description"), t("dash.my_quizzes"), t("common.status"), t("common.actions")]}>
          {data.map((c) => (
            <tr key={c.id}>
              <td className="px-3 py-2.5 font-medium text-text">{c.name}</td>
              <td className="px-3 py-2.5 text-muted">{c.description}</td>
              <td className="px-3 py-2.5 tabular-nums">{c.quiz_count ?? 0}</td>
              <td className="px-3 py-2.5"><Badge tone={c.is_active ? "success" : "neutral"}>{c.is_active ? t("admin.active") : "—"}</Badge></td>
              <td className="px-3 py-2.5">
                <div className="flex gap-1">
                  <Button size="sm" variant="ghost" onClick={() => {
                    const n = window.prompt(t("common.title"), c.name);
                    if (n?.trim()) void act(() => categoryApi.update(c.id, { name: n.trim() }));
                  }}>{t("common.edit")}</Button>
                  <Button size="sm" variant="ghost" onClick={() => act(() => categoryApi.update(c.id, { is_active: !c.is_active }))}>
                    {c.is_active ? t("admin.deactivate") : t("admin.activate")}
                  </Button>
                  <Button size="sm" variant="ghost" className="text-danger"
                    onClick={() => window.confirm(`${t("common.delete")}: ${c.name}?`) && act(() => categoryApi.remove(c.id))}>{t("common.delete")}</Button>
                </div>
              </td>
            </tr>
          ))}
        </Table>
      )}
    </div>
  );
}
