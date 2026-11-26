import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Badge, Button, EmptyState, ErrorState, Input, Loading, Modal, PageHeader, Pagination, Select, Table } from "../../components/ui";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useToast } from "../../contexts/ToastContext";
import { useAsync, useDebounced } from "../../hooks/useAsync";
import { formatDate } from "../../i18n";
import { errorMessage } from "../../services/api";
import { quizApi } from "../../services/endpoints";

export default function MyQuizzes() {
  const { t, language } = usePreferences();
  const toast = useToast();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(params.get("new") === "1");
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const q = useDebounced(search);
  const { data, loading, error, reload } = useAsync(() => quizApi.list({ mine: 1, search: q, status, page }), [q, status, page]);

  useEffect(() => {
    if (params.get("new") === "1") {
      setCreating(true);
      setParams({}, { replace: true });
    }
  }, [params, setParams]);

  const create = async () => {
    if (!title.trim()) return;
    setBusy(true);
    try {
      const quiz = await quizApi.create({ title: title.trim() });
      navigate(`/creator/quizzes/${quiz.id}/edit`);
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  const importQuiz = async (file: File | undefined) => {
    if (!file) return;
    try {
      const res = await quizApi.importJson(null, file);
      toast.success(t("import.done", res.summary));
      navigate(`/creator/quizzes/${res.quiz.id}/edit?step=2`);
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };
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
      <PageHeader
        title={t("nav.my_quizzes")}
        actions={
          <>
            <Button variant="secondary" onClick={() => fileRef.current?.click()}>{t("editor.json_import")}</Button>
            <input ref={fileRef} type="file" accept=".json" hidden onChange={(e) => importQuiz(e.target.files?.[0])} />
            <Button onClick={() => setCreating(true)}>+ {t("quiz.new")}</Button>
          </>
        }
      />
      <div className="mb-4 grid gap-3 sm:grid-cols-[1fr_200px]">
        <Input placeholder={t("common.search")} value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
        <Select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} aria-label={t("common.status")}>
          <option value="">{t("common.all")}</option>
          <option value="draft">{t("quiz.status.draft")}</option>
          <option value="published">{t("quiz.status.published")}</option>
          <option value="archived">{t("quiz.status.archived")}</option>
        </Select>
      </div>
      {loading ? <Loading /> : error ? <ErrorState message={error} onRetry={reload} /> : !data?.results.length ? (
        <EmptyState title={t("quiz.no_quizzes")}><Button onClick={() => setCreating(true)}>+ {t("quiz.new")}</Button></EmptyState>
      ) : (
        <>
          <Table head={[t("common.title"), t("common.status"), t("common.questions"), t("dash.attempts"), t("common.date"), t("common.actions")]}>
            {data.results.map((quiz) => (
              <tr key={quiz.id}>
                <td className="px-3 py-2.5">
                  <Link to={`/creator/quizzes/${quiz.id}/edit`} className="font-medium text-text hover:text-accent">{quiz.title}</Link>
                  <div className="text-xs text-muted">{t(`quiz.visibility.${quiz.visibility}`)}</div>
                </td>
                <td className="px-3 py-2.5">
                  <Badge tone={quiz.status === "published" ? "success" : quiz.status === "draft" ? "neutral" : "warning"}>{t(`quiz.status.${quiz.status}`)}</Badge>
                </td>
                <td className="px-3 py-2.5 tabular-nums text-text">{quiz.question_count}</td>
                <td className="px-3 py-2.5 tabular-nums text-text">{quiz.attempt_count}</td>
                <td className="px-3 py-2.5 text-muted">{formatDate(quiz.updated_at, language)}</td>
                <td className="px-3 py-2.5">
                  <div className="flex flex-wrap gap-1">
                    <Link to={`/creator/quizzes/${quiz.id}/edit`}><Button size="sm" variant="secondary">{t("common.edit")}</Button></Link>
                    <Link to={`/creator/analytics/${quiz.id}`}><Button size="sm" variant="ghost">{t("nav.analytics")}</Button></Link>
                    <Button size="sm" variant="ghost" onClick={() => act(() => quizApi.duplicate(quiz.id))}>{t("common.duplicate")}</Button>
                    {quiz.status !== "archived" && <Button size="sm" variant="ghost" onClick={() => act(() => quizApi.archive(quiz.id))}>{t("quiz.archive")}</Button>}
                    <Button size="sm" variant="ghost" className="text-danger"
                      onClick={() => window.confirm(t("quiz.delete_confirm")) && act(() => quizApi.remove(quiz.id))}>{t("common.delete")}</Button>
                  </div>
                </td>
              </tr>
            ))}
          </Table>
          <Pagination page={page} count={data.count} pageSize={20} onPage={setPage} />
        </>
      )}
      <Modal open={creating} onClose={() => setCreating(false)} title={t("quiz.new")}
        footer={<><Button variant="secondary" onClick={() => setCreating(false)}>{t("common.cancel")}</Button><Button onClick={create} loading={busy} disabled={!title.trim()}>{t("common.create")}</Button></>}>
        <Input label={t("common.title")} value={title} autoFocus onChange={(e) => setTitle(e.target.value)} onKeyDown={(e) => e.key === "Enter" && create()} />
      </Modal>
    </div>
  );
}
