import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Badge, Button, ErrorState, Input, Loading, PageHeader, Pagination, Select, Table } from "../../components/ui";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useToast } from "../../contexts/ToastContext";
import { useAsync, useDebounced } from "../../hooks/useAsync";
import { formatDate } from "../../i18n";
import { errorMessage } from "../../services/api";
import { adminApi } from "../../services/endpoints";

export default function AdminModeration() {
  const { t, language } = usePreferences();
  const toast = useToast();
  const [params] = useSearchParams();
  const [search, setSearch] = useState("");
  const [moderation, setModeration] = useState(params.get("moderation_status") ?? "");
  const [page, setPage] = useState(1);
  const q = useDebounced(search);
  const { data, loading, error, reload } = useAsync(() => adminApi.quizzes({ search: q, moderation_status: moderation, page }), [q, moderation, page]);

  const act = async (fn: () => Promise<unknown>) => {
    try {
      await fn();
      void reload();
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  return (
    <div>
      <PageHeader title={t("nav.moderation")} />
      <div className="mb-4 grid gap-3 sm:grid-cols-[1fr_220px]">
        <Input placeholder={t("common.search")} value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
        <Select value={moderation} onChange={(e) => { setModeration(e.target.value); setPage(1); }} aria-label={t("common.status")}>
          <option value="">{t("common.all")}</option>
          <option value="pending">{t("quiz.moderation.pending")}</option>
          <option value="approved">{t("admin.approve")}</option>
          <option value="rejected">{t("quiz.moderation.rejected")}</option>
        </Select>
      </div>
      {loading ? <Loading /> : error ? <ErrorState message={error} onRetry={reload} /> : data && (
        <>
          <Table head={[t("common.title"), t("admin.owner"), t("common.status"), t("common.questions"), t("common.date"), t("common.actions")]}>
            {data.results.map((quiz) => (
              <tr key={quiz.id}>
                <td className="px-3 py-2.5"><Link to={`/quizzes/${quiz.id}`} className="font-medium text-text hover:text-accent">{quiz.title}</Link></td>
                <td className="px-3 py-2.5 text-muted">{quiz.owner.username}</td>
                <td className="px-3 py-2.5">
                  <div className="flex flex-wrap gap-1">
                    <Badge>{t(`quiz.status.${quiz.status}`)}</Badge>
                    <Badge tone={quiz.moderation_status === "approved" ? "success" : quiz.moderation_status === "pending" ? "warning" : "danger"}>{quiz.moderation_status}</Badge>
                  </div>
                </td>
                <td className="px-3 py-2.5 tabular-nums">{quiz.question_count}</td>
                <td className="px-3 py-2.5 text-muted">{formatDate(quiz.updated_at, language)}</td>
                <td className="px-3 py-2.5">
                  <div className="flex flex-wrap gap-1">
                    <Button size="sm" variant="secondary" onClick={() => act(() => adminApi.moderate(quiz.id, "approved"))}>{t("admin.approve")}</Button>
                    <Button size="sm" variant="ghost" onClick={() => {
                      const note = window.prompt(t("admin.reject"), "");
                      if (note !== null) void act(() => adminApi.moderate(quiz.id, "rejected", note));
                    }}>{t("admin.reject")}</Button>
                    <Button size="sm" variant="ghost" className="text-danger"
                      onClick={() => window.confirm(t("quiz.delete_confirm")) && act(() => adminApi.deleteQuiz(quiz.id))}>{t("common.delete")}</Button>
                  </div>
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
