import { useState } from "react";
import QuestionForm, { toDraft } from "../../components/editor/QuestionForm";
import { Badge, Button, Card, cx, Input, PageHeader, Select, Tabs, Textarea } from "../../components/ui";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useToast } from "../../contexts/ToastContext";
import { useAsync } from "../../hooks/useAsync";
import { LANGUAGES, type TranslationKey } from "../../i18n";
import { errorMessage } from "../../services/api";
import { aiApi, bankApi, quizApi } from "../../services/endpoints";
import type { AIItem, QuestionDraft } from "../../types";

export default function AIAssistant() {
  const { t, language } = usePreferences();
  const toast = useToast();
  const status = useAsync(() => aiApi.status(), []);
  const quizzes = useAsync(() => quizApi.list({ mine: 1, page_size: 100 }), []);
  const [mode, setMode] = useState<"topic" | "text">("topic");
  const [topic, setTopic] = useState("");
  const [text, setText] = useState("");
  const [count, setCount] = useState(5);
  const [lang, setLang] = useState(language);
  const [difficulty, setDifficulty] = useState("");
  const [qtype, setQtype] = useState("");
  const [busy, setBusy] = useState<"gen" | "review" | "save" | null>(null);
  const [items, setItems] = useState<AIItem[]>([]);
  const [picked, setPicked] = useState<Set<number>>(new Set());
  const [notice, setNotice] = useState("");
  const [editing, setEditing] = useState<number | null>(null);
  const [targetQuiz, setTargetQuiz] = useState("");

  const generate = async () => {
    setBusy("gen");
    try {
      const res = await aiApi.generate({
        topic: mode === "topic" ? topic : undefined, text: mode === "text" ? text : undefined, count, language: lang,
        difficulty: difficulty || null, question_type: qtype || null,
      });
      setItems(res.items);
      setPicked(new Set(res.items.map((_, i) => i).filter((i) => !res.items[i].errors.length)));
      setNotice(res.notice);
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };
  const review = async () => {
    setBusy("review");
    try {
      const res = await aiApi.review(items.map((i) => i.question), lang);
      setItems((prev) => prev.map((it, i) => ({ ...it, review_notes: res.items[i]?.review_notes ?? it.review_notes })));
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };
  const saveSelected = async () => {
    setBusy("save");
    try {
      const rows = [...picked].map((i) => ({ row: i + 1, data: items[i].question }));
      const res = await bankApi.commit(rows, { source: "ai", quiz: targetQuiz ? Number(targetQuiz) : null, skip_duplicates: true });
      toast.success(t("import.done", res.summary));
      const failed = new Set(res.failed.map((f) => f.row - 1));
      setItems((prev) => prev.filter((_, i) => !picked.has(i) || failed.has(i)));
      setPicked(new Set());
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };
  const updateItem = async (draft: QuestionDraft) => {
    if (editing === null) return;
    setItems((prev) => prev.map((it, i) => (i === editing ? { ...it, question: draft, errors: [] } : it)));
    setEditing(null);
  };

  return (
    <div className="space-y-6">
      <PageHeader title={t("ai.title")} subtitle={t("ai.edit_before_save")} />
      {status.data && (
        <div className={cx("rounded-2xl border px-4 py-3 text-sm", status.data.configured ? "border-success/40 bg-success/5 text-success" : "border-warning/40 bg-warning/5 text-warning")}>
          <b>{status.data.configured ? t("ai.configured", { provider: `${status.data.provider} · ${status.data.model ?? ""}` }) : t("ai.not_configured")}</b>
          {!status.data.configured && <span className="block text-muted">{status.data.message}</span>}
        </div>
      )}
      <Card>
        <Tabs value={mode} onChange={setMode} items={[{ value: "topic", label: t("ai.from_topic") }, { value: "text", label: t("ai.from_text") }]} />
        <div className="grid gap-4 md:grid-cols-4">
          {mode === "topic" ? (
            <Input label={t("ai.topic")} value={topic} onChange={(e) => setTopic(e.target.value)} className="md:col-span-4" maxLength={300} />
          ) : (
            <Textarea label={t("ai.text")} value={text} onChange={(e) => setText(e.target.value)} rows={8} className="md:col-span-4" maxLength={20000} />
          )}
          <Input type="number" min={1} max={20} label={t("ai.count")} value={count} onChange={(e) => setCount(Math.max(1, Math.min(20, Number(e.target.value) || 1)))} />
          <Select label={t("common.language")} value={lang} onChange={(e) => setLang(e.target.value as typeof lang)}>
            {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
          </Select>
          <Select label={t("question.difficulty")} value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
            <option value="">—</option>
            {(["easy", "medium", "hard"] as const).map((d) => <option key={d} value={d}>{t(`question.difficulty.${d}`)}</option>)}
          </Select>
          <Select label={t("question.type")} value={qtype} onChange={(e) => setQtype(e.target.value)}>
            <option value="">—</option>
            {(["single", "multiple", "true_false"] as const).map((d) => <option key={d} value={d}>{t(`question.type.${d}`)}</option>)}
          </Select>
        </div>
        <Button className="mt-4" onClick={generate} loading={busy === "gen"} disabled={mode === "topic" ? !topic.trim() : text.trim().length < 50}>
          ✦ {busy === "gen" ? t("ai.generating") : t("ai.generate")}
        </Button>
      </Card>

      {notice && <p className="rounded-xl bg-surface-2 px-4 py-3 text-sm text-muted">{notice}</p>}

      {items.length > 0 && (
        <Card
          title={`${t("common.questions")} (${items.length})`}
          actions={
            <>
              <Button variant="secondary" size="sm" onClick={review} loading={busy === "review"}>{t("ai.review")}</Button>
              <Select value={targetQuiz} onChange={(e) => setTargetQuiz(e.target.value)} aria-label={t("import.target")}>
                <option value="">{t("nav.question_bank")}</option>
                {quizzes.data?.results.map((q) => <option key={q.id} value={q.id}>{q.title}</option>)}
              </Select>
              <Button size="sm" onClick={saveSelected} loading={busy === "save"} disabled={!picked.size}>
                {t("ai.save_selected")} ({picked.size})
              </Button>
            </>
          }
        >
          <ul className="space-y-3">
            {items.map((it, i) => (
              <li key={i} className={cx("rounded-2xl border p-4", picked.has(i) ? "border-accent" : "border-border")}>
                <div className="flex items-start gap-3">
                  <input type="checkbox" className="mt-1 h-4 w-4" checked={picked.has(i)}
                    onChange={() => setPicked((s) => { const n = new Set(s); if (n.has(i)) n.delete(i); else n.add(i); return n; })} />
                  <div className="min-w-0 flex-1">
                    <p className="font-medium text-text">{it.question.text}</p>
                    <ul className="mt-2 grid gap-1 text-sm sm:grid-cols-2">
                      {it.question.options.map((o, j) => (
                        <li key={j} className={o.is_correct ? "font-semibold text-success" : "text-muted"}>{o.is_correct ? "✓" : "•"} {o.text}</li>
                      ))}
                    </ul>
                    {it.question.explanation && <p className="mt-2 text-xs text-muted">{it.question.explanation}</p>}
                    <div className="mt-2 flex flex-wrap gap-1">
                      <Badge>{t(`question.difficulty.${it.question.difficulty}` as TranslationKey)}</Badge>
                      {it.question.time_limit && <Badge>{it.question.time_limit} {t("common.seconds")}</Badge>}
                    </div>
                    {[...it.errors, ...it.review_notes].length > 0 && (
                      <div className="mt-2 rounded-xl bg-warning/10 px-3 py-2 text-xs text-warning">
                        <b>{t("ai.notes")}:</b> {[...it.errors, ...it.review_notes].join(" · ")}
                      </div>
                    )}
                  </div>
                  <Button size="sm" variant="ghost" onClick={() => setEditing(i)}>{t("common.edit")}</Button>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      )}
      <QuestionForm open={editing !== null} title={t("question.edit")} initial={editing !== null ? toDraft(items[editing].question) : null}
        onClose={() => setEditing(null)} onSave={updateItem} />
    </div>
  );
}
