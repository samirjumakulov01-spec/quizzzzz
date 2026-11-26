import { useState } from "react";
import ImportWizard from "../../components/editor/ImportWizard";
import QuestionForm, { emptyDraft, toDraft } from "../../components/editor/QuestionForm";
import { Badge, Button, cx, EmptyState, ErrorState, Input, Loading, Modal, PageHeader, Pagination, Select } from "../../components/ui";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useToast } from "../../contexts/ToastContext";
import { useAsync, useDebounced } from "../../hooks/useAsync";
import type { TranslationKey } from "../../i18n";
import { downloadFile, errorMessage } from "../../services/api";
import { bankApi, questionApi, quizApi } from "../../services/endpoints";
import type { Question, QuestionDraft } from "../../types";

const PAGE = 25;

export default function QuestionBank() {
  const { t } = usePreferences();
  const toast = useToast();
  const [search, setSearch] = useState("");
  const [filters, setFilters] = useState({ difficulty: "", question_type: "", topic: "", collection: "", bank: "" });
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [editing, setEditing] = useState<Question | "new" | null>(null);
  const [importFmt, setImportFmt] = useState<"csv" | "json" | null>(null);
  const [addToQuiz, setAddToQuiz] = useState(false);
  const q = useDebounced(search);
  const list = useAsync(() => questionApi.list({ search: q, ...filters, page, page_size: PAGE }), [q, filters, page]);
  const topics = useAsync(() => questionApi.topics(), []);
  const collections = useAsync(() => bankApi.collections(), []);
  const banks = useAsync(() => bankApi.banks(), []);

  const setFilter = (k: keyof typeof filters, v: string) => {
    setFilters((f) => ({ ...f, [k]: v }));
    setPage(1);
  };
  const toggle = (id: number) => setSelected((s) => {
    const n = new Set(s);
    if (n.has(id)) n.delete(id);
    else n.add(id);
    return n;
  });
  const reload = () => {
    void list.reload();
    void topics.reload();
    void collections.reload();
    void banks.reload();
  };

  const save = async (draft: QuestionDraft) => {
    if (editing && editing !== "new") await questionApi.update(editing.id, draft);
    else await questionApi.create({ ...draft, bank: filters.bank ? Number(filters.bank) : null });
    setEditing(null);
    toast.success(t("common.saved"));
    reload();
  };
  const remove = async (ids: number[]) => {
    if (!window.confirm(t("question.delete_confirm"))) return;
    try {
      await questionApi.bulkDelete(ids);
      setSelected(new Set());
      reload();
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };
  const newCollection = async () => {
    const name = window.prompt(t("bank.new_collection"));
    if (!name?.trim()) return;
    try {
      const col = await bankApi.createCollection(name.trim());
      if (selected.size) await bankApi.addToCollection(col.id, [...selected]);
      reload();
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };
  const addToCollection = async (id: string) => {
    if (!id || !selected.size) return;
    await bankApi.addToCollection(Number(id), [...selected]).catch((err) => toast.error(errorMessage(err)));
    toast.success(t("bank.added", { count: selected.size }));
    reload();
  };
  const exportAs = (type: "csv" | "json") => {
    const query = new URLSearchParams({ type });
    if (selected.size) query.set("ids", [...selected].join(","));
    else {
      if (filters.bank) query.set("bank", filters.bank);
      if (filters.collection) query.set("collection", filters.collection);
    }
    downloadFile(`/question-bank/export/?${query}`, `questions.${type}`).catch((err) => toast.error(errorMessage(err)));
  };

  const pageIds = list.data?.results.map((x) => x.id) ?? [];
  const allOnPage = pageIds.length > 0 && pageIds.every((id) => selected.has(id));

  return (
    <div className="pb-6">
      <PageHeader
        title={t("bank.title")}
        subtitle={`${t("bank.subtitle")} · ${list.data?.count ?? 0}`}
        actions={
          <>
            <Button variant="secondary" onClick={() => setImportFmt("csv")}>{t("editor.csv_import")}</Button>
            <Button variant="secondary" onClick={() => setImportFmt("json")}>{t("editor.json_import")}</Button>
            <Button variant="secondary" onClick={() => exportAs("json")}>{t("bank.export_json")}</Button>
            <Button variant="secondary" onClick={() => exportAs("csv")}>{t("bank.export_csv")}</Button>
            <Button onClick={() => setEditing("new")}>+ {t("question.new")}</Button>
          </>
        }
      />
      <div className="grid gap-6 lg:grid-cols-[240px_1fr]">
        <aside className="space-y-4">
          <div className="rounded-2xl border border-border bg-surface p-3">
            <div className="mb-2 flex items-center justify-between px-1">
              <span className="text-xs font-semibold uppercase tracking-wide text-muted">{t("bank.collections")}</span>
              <button className="text-sm text-accent" onClick={newCollection} aria-label={t("bank.new_collection")}>+</button>
            </div>
            <ul className="space-y-0.5 text-sm">
              <li>
                <button onClick={() => setFilter("collection", "")} className={cx("w-full rounded-lg px-2 py-1.5 text-start", !filters.collection ? "bg-accent-soft text-accent" : "text-text hover:bg-surface-2")}>
                  {t("common.all")}
                </button>
              </li>
              {collections.data?.map((c) => (
                <li key={c.id} className="group flex items-center">
                  <button onClick={() => setFilter("collection", String(c.id))}
                    className={cx("flex-1 rounded-lg px-2 py-1.5 text-start", filters.collection === String(c.id) ? "bg-accent-soft text-accent" : "text-text hover:bg-surface-2")}>
                    {c.name} <span className="text-xs text-muted">({c.question_count})</span>
                  </button>
                  <button className="invisible px-1 text-xs text-danger group-hover:visible" aria-label={t("common.delete")}
                    onClick={() => window.confirm(`${t("common.delete")}: ${c.name}?`) && bankApi.removeCollection(c.id).then(reload)}>✕</button>
                </li>
              ))}
            </ul>
          </div>
          {banks.data && banks.data.length > 1 && (
            <Select label="Bank" value={filters.bank} onChange={(e) => setFilter("bank", e.target.value)}>
              <option value="">{t("common.all")}</option>
              {banks.data.map((b) => <option key={b.id} value={b.id}>{b.name} ({b.question_count})</option>)}
            </Select>
          )}
          <Select label={t("bank.filter_topic")} value={filters.topic} onChange={(e) => setFilter("topic", e.target.value)}>
            <option value="">{t("common.all")}</option>
            {topics.data?.map((tp) => <option key={tp.topic} value={tp.topic}>{tp.topic} ({tp.count})</option>)}
          </Select>
          <Select label={t("bank.filter_difficulty")} value={filters.difficulty} onChange={(e) => setFilter("difficulty", e.target.value)}>
            <option value="">{t("common.all")}</option>
            {(["easy", "medium", "hard"] as const).map((d) => <option key={d} value={d}>{t(`question.difficulty.${d}`)}</option>)}
          </Select>
          <Select label={t("bank.filter_type")} value={filters.question_type} onChange={(e) => setFilter("question_type", e.target.value)}>
            <option value="">{t("common.all")}</option>
            {(["single", "multiple", "true_false"] as const).map((d) => <option key={d} value={d}>{t(`question.type.${d}`)}</option>)}
          </Select>
        </aside>
        <section>
          <Input placeholder={t("common.search")} value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} className="mb-3" />
          {selected.size > 0 && (
            <div className="mb-3 flex flex-wrap items-center gap-2 rounded-xl border border-accent/40 bg-accent-soft px-3 py-2 text-sm">
              <span className="font-medium text-accent">{t("common.selected", { count: selected.size })}</span>
              <Button size="sm" onClick={() => setAddToQuiz(true)}>{t("bank.add_to_quiz")}</Button>
              <select className="h-8 rounded-lg border border-border bg-surface px-2 text-xs text-text" value="" onChange={(e) => addToCollection(e.target.value)} aria-label={t("bank.add_to_collection")}>
                <option value="">{t("bank.add_to_collection")}…</option>
                {collections.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
              <Button size="sm" variant="danger" onClick={() => remove([...selected])}>{t("common.delete")}</Button>
              <Button size="sm" variant="ghost" onClick={() => setSelected(new Set())}>{t("common.cancel")}</Button>
            </div>
          )}
          {list.loading ? <Loading /> : list.error ? <ErrorState message={list.error} onRetry={list.reload} /> : !list.data?.results.length ? (
            <EmptyState title={t("common.empty")}><Button onClick={() => setImportFmt("csv")}>{t("editor.csv_import")}</Button></EmptyState>
          ) : (
            <>
              <label className="mb-2 flex items-center gap-2 px-1 text-sm text-muted">
                <input type="checkbox" checked={allOnPage} onChange={() => setSelected((s) => {
                  const n = new Set(s);
                  pageIds.forEach((id) => (allOnPage ? n.delete(id) : n.add(id)));
                  return n;
                })} />
                {t("bank.select_all")}
              </label>
              <ul className="space-y-2">
                {list.data.results.map((qq) => (
                  <li key={qq.id} className={cx("flex items-start gap-3 rounded-2xl border bg-surface p-4", selected.has(qq.id) ? "border-accent" : "border-border")}>
                    <input type="checkbox" className="mt-1 h-4 w-4" checked={selected.has(qq.id)} onChange={() => toggle(qq.id)} aria-label={qq.text} />
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-medium text-text">{qq.text}</p>
                      <p className="mt-1 text-xs text-muted">
                        {qq.options.map((o) => (o.is_correct ? `✓ ${o.text}` : o.text)).join(" · ")}
                      </p>
                      <div className="mt-2 flex flex-wrap gap-1">
                        <Badge>{t(`question.type.${qq.question_type}` as TranslationKey)}</Badge>
                        <Badge>{t(`question.difficulty.${qq.difficulty}` as TranslationKey)}</Badge>
                        <Badge>{qq.points} {t("common.points")}</Badge>
                        {qq.time_limit && <Badge>{qq.time_limit} {t("common.seconds")}</Badge>}
                        {qq.topic && <Badge tone="accent">{qq.topic}</Badge>}
                        {!!qq.usage_count && <Badge tone="success">{t("question.used_in", { count: qq.usage_count })}</Badge>}
                        <Badge>{qq.source}</Badge>
                      </div>
                    </div>
                    <div className="flex shrink-0 gap-1">
                      <Button size="sm" variant="ghost" onClick={() => setEditing(qq)}>{t("common.edit")}</Button>
                      <Button size="sm" variant="ghost" onClick={() => questionApi.duplicate(qq.id).then(reload).catch((e) => toast.error(errorMessage(e)))}>{t("common.duplicate")}</Button>
                      <Button size="sm" variant="ghost" className="text-danger" onClick={() => remove([qq.id])}>✕</Button>
                    </div>
                  </li>
                ))}
              </ul>
              <Pagination page={page} count={list.data.count} pageSize={PAGE} onPage={setPage} />
            </>
          )}
        </section>
      </div>
      <QuestionForm
        open={!!editing}
        title={editing === "new" ? t("question.new") : t("question.edit")}
        initial={editing && editing !== "new" ? toDraft(editing) : emptyDraft()}
        questionId={editing && editing !== "new" ? editing.id : undefined}
        onClose={() => setEditing(null)}
        onSave={save}
      />
      <ImportWizard open={!!importFmt} format={importFmt ?? "csv"} onClose={() => setImportFmt(null)} onImported={reload} />
      <AddToQuizModal open={addToQuiz} ids={[...selected]} onClose={() => setAddToQuiz(false)} onDone={() => { setSelected(new Set()); reload(); }} />
    </div>
  );
}

function AddToQuizModal({ open, ids, onClose, onDone }: { open: boolean; ids: number[]; onClose: () => void; onDone: () => void }) {
  const { t } = usePreferences();
  const toast = useToast();
  const quizzes = useAsync(() => (open ? quizApi.list({ mine: 1, page_size: 100 }) : Promise.resolve(null)), [open]);
  const [quiz, setQuiz] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true);
    try {
      const res = await quizApi.addQuestions(Number(quiz), ids);
      toast.success(t("bank.added", { count: res.added }));
      onDone();
      onClose();
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal open={open} onClose={onClose} title={t("bank.add_to_quiz")}
      footer={<><Button variant="secondary" onClick={onClose}>{t("common.cancel")}</Button><Button disabled={!quiz} loading={busy} onClick={submit}>{t("common.confirm")}</Button></>}>
      <Select label={t("bank.select_quiz")} value={quiz} onChange={(e) => setQuiz(e.target.value)}>
        <option value="">—</option>
        {quizzes.data?.results.map((q) => <option key={q.id} value={q.id}>{q.title}</option>)}
      </Select>
      <p className="mt-2 text-sm text-muted">{t("common.selected", { count: ids.length })}</p>
    </Modal>
  );
}
