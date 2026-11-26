import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import BankPicker from "../../components/editor/BankPicker";
import BottomActionPanel from "../../components/editor/BottomActionPanel";
import ImportWizard from "../../components/editor/ImportWizard";
import QuestionForm, { emptyDraft, toDraft } from "../../components/editor/QuestionForm";
import { Badge, Button, Card, cx, ErrorState, Input, Loading, Modal, PageHeader, Select, Textarea, Toggle } from "../../components/ui";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useToast } from "../../contexts/ToastContext";
import { useAsync } from "../../hooks/useAsync";
import { useUnsavedChanges } from "../../hooks/useUnsavedChanges";
import type { TranslationKey } from "../../i18n";
import { downloadFile, errorMessage } from "../../services/api";
import { categoryApi, questionApi, quizApi, roundApi } from "../../services/endpoints";
import type { QuestionDraft, Quiz, QuizQuestionLink, Round } from "../../types";

type Settings = Pick<
  Quiz,
  | "title" | "description" | "category" | "visibility" | "questions_per_attempt" | "default_question_time"
  | "pass_percentage" | "shuffle_questions" | "shuffle_options" | "show_answers_after"
>;
const SETTINGS_KEYS: (keyof Settings)[] = [
  "title", "description", "category", "visibility", "questions_per_attempt", "default_question_time",
  "pass_percentage", "shuffle_questions", "shuffle_options", "show_answers_after",
];
const STEPS: TranslationKey[] = ["editor.step.settings", "editor.step.questions", "editor.step.publish"];
const pick = (q: Quiz): Settings => Object.fromEntries(SETTINGS_KEYS.map((k) => [k, q[k]])) as Settings;

export default function QuizEditor() {
  const { id } = useParams();
  const quizId = Number(id);
  const [params, setParams] = useSearchParams();
  const step = Math.min(3, Math.max(1, Number(params.get("step")) || 1));
  const setStep = (s: number) => setParams({ step: String(s) }, { replace: true });
  const { t } = usePreferences();
  const toast = useToast();

  const quizQ = useAsync(() => quizApi.get(quizId), [quizId]);
  const linksQ = useAsync(() => quizApi.questions(quizId), [quizId]);
  const roundsQ = useAsync(() => roundApi.list(quizId), [quizId]);
  const categories = useAsync(() => categoryApi.list(), []);

  const [settings, setSettings] = useState<Settings | null>(null);
  const [saved, setSaved] = useState<Settings | null>(null);
  const [saving, setSaving] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [editor, setEditor] = useState<{ link?: QuizQuestionLink; round?: number | null } | null>(null);
  const [preview, setPreview] = useState<QuizQuestionLink | null>(null);
  const [bankOpen, setBankOpen] = useState(false);
  const [importFmt, setImportFmt] = useState<"csv" | "json" | null>(null);
  const [assignOpen, setAssignOpen] = useState(false);

  useEffect(() => {
    if (quizQ.data) {
      setSettings(pick(quizQ.data));
      setSaved(pick(quizQ.data));
    }
  }, [quizQ.data]);

  const dirty = useMemo(() => !!settings && !!saved && SETTINGS_KEYS.some((k) => settings[k] !== saved[k]), [settings, saved]);
  useUnsavedChanges(dirty, t("common.unsaved"));

  const save = useCallback(async () => {
    if (!settings || !dirty) return true;
    if (!settings.title.trim()) {
      toast.error(`${t("common.title")}?`);
      return false;
    }
    setSaving(true);
    try {
      const updated = await quizApi.update(quizId, settings);
      setSaved(pick(updated));
      quizQ.setData(updated);
      return true;
    } catch (err) {
      toast.error(errorMessage(err));
      return false;
    } finally {
      setSaving(false);
    }
  }, [settings, dirty, quizId, toast, t, quizQ]);

  // autosave 1.5s after the last change
  const saveRef = useRef(save);
  saveRef.current = save;
  useEffect(() => {
    if (!dirty) return;
    const timer = window.setTimeout(() => void saveRef.current(), 1500);
    return () => window.clearTimeout(timer);
  }, [settings, dirty]);

  const reloadAll = () => {
    void linksQ.reload();
    void roundsQ.reload();
    void quizQ.reload();
  };

  if (quizQ.loading || !settings) return <Loading />;
  if (quizQ.error || !quizQ.data) return <ErrorState message={quizQ.error ?? ""} onRetry={quizQ.reload} />;
  const quiz = quizQ.data;
  const links = linksQ.data ?? [];
  const rounds = roundsQ.data ?? [];
  const set = <K extends keyof Settings>(k: K, v: Settings[K]) => setSettings((s) => (s ? { ...s, [k]: v } : s));

  // ---------------------------------------------------------------- question actions
  const saveQuestion = async (draft: QuestionDraft) => {
    if (editor?.link) {
      await questionApi.update(editor.link.question_id, draft);
    } else {
      const created = await questionApi.create(draft);
      await quizApi.addQuestions(quizId, [created.id], editor?.round ?? null);
    }
    setEditor(null);
    toast.success(t("common.saved"));
    reloadAll();
  };
  const duplicateLink = async (link: QuizQuestionLink) => {
    try {
      const copy = await questionApi.duplicate(link.question_id);
      await quizApi.addQuestions(quizId, [copy.id], link.round);
      reloadAll();
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };
  const removeLink = async (link: QuizQuestionLink) => {
    if (!window.confirm(t("question.delete_confirm"))) return;
    await quizApi.removeLink(quizId, link.id).catch((err) => toast.error(errorMessage(err)));
    reloadAll();
  };
  const moveLink = async (link: QuizQuestionLink, dir: -1 | 1) => {
    const order = links.map((l) => l.id);
    const i = order.indexOf(link.id);
    const j = i + dir;
    if (j < 0 || j >= order.length) return;
    [order[i], order[j]] = [order[j], order[i]];
    linksQ.setData(order.map((lid) => links.find((l) => l.id === lid)!));
    try {
      await quizApi.reorder(quizId, order);
    } catch (err) {
      toast.error(errorMessage(err));
      void linksQ.reload();
    }
  };
  const moveToRound = async (link: QuizQuestionLink, roundId: number | null) => {
    try {
      await quizApi.moveQuestion(quizId, link.id, roundId);
      reloadAll();
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };
  const overrideLink = async (link: QuizQuestionLink, data: { points_override?: number | null; time_limit_override?: number | null }) => {
    try {
      await quizApi.updateLink(quizId, link.id, data);
      void linksQ.reload();
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  // ---------------------------------------------------------------- round actions
  const newRound = async () => {
    const title = window.prompt(t("editor.round_title"), `${t("editor.new_round")} ${rounds.length + 1}`);
    if (!title?.trim()) return;
    try {
      await roundApi.create({ quiz: quizId, title: title.trim() });
      void roundsQ.reload();
      if (step !== 2) setStep(2);
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };
  const renameRound = async (r: Round) => {
    const title = window.prompt(t("editor.round_title"), r.title);
    if (!title?.trim()) return;
    await roundApi.update(r.id, { title: title.trim() }).catch((err) => toast.error(errorMessage(err)));
    void roundsQ.reload();
  };
  const deleteRound = async (r: Round) => {
    if (!window.confirm(`${t("editor.delete_round")}: ${r.title}?`)) return;
    await roundApi.remove(r.id).catch((err) => toast.error(errorMessage(err)));
    reloadAll();
  };
  const moveRound = async (r: Round, dir: -1 | 1) => {
    const ids = rounds.map((x) => x.id);
    const i = ids.indexOf(r.id);
    const j = i + dir;
    if (j < 0 || j >= ids.length) return;
    [ids[i], ids[j]] = [ids[j], ids[i]];
    await roundApi.reorder(quizId, ids).catch((err) => toast.error(errorMessage(err)));
    void roundsQ.reload();
  };

  // ---------------------------------------------------------------- publish
  const publish = async (on: boolean) => {
    if (!(await save())) return;
    try {
      const q = on ? await quizApi.publish(quizId) : await quizApi.unpublish(quizId);
      quizQ.setData(q);
      toast.success(t(on ? "quiz.status.published" : "quiz.status.draft"));
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };
  const exportJson = async () => {
    setExporting(true);
    try {
      await save();
      await downloadFile(`/quizzes/${quizId}/export/`, `quiz-${quizId}.json`);
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setExporting(false);
    }
  };

  const groups: { round: Round | null; items: QuizQuestionLink[] }[] = [
    ...rounds.map((r) => ({ round: r, items: links.filter((l) => l.round === r.id) })),
    { round: null, items: links.filter((l) => !l.round || !rounds.some((r) => r.id === l.round)) },
  ];

  return (
    <div className="pb-28">
      <PageHeader
        title={settings.title || t("editor.title")}
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            <Badge tone={quiz.status === "published" ? "success" : "neutral"}>{t(`quiz.status.${quiz.status}`)}</Badge>
            {quiz.moderation_status === "pending" && <Badge tone="warning">{t("quiz.moderation.pending")}</Badge>}
            {quiz.moderation_status === "rejected" && <Badge tone="danger">{t("quiz.moderation.rejected")}{quiz.moderation_note && `: ${quiz.moderation_note}`}</Badge>}
            <span>{links.length} {t("common.questions").toLowerCase()} · {t("editor.autosave_on")}</span>
          </span>
        }
        actions={<Link to={`/quizzes/${quizId}`}><Button variant="secondary">{t("common.preview")}</Button></Link>}
      />

      <ol className="mb-6 flex flex-wrap gap-2">
        {STEPS.map((key, i) => (
          <li key={key}>
            <button
              onClick={() => setStep(i + 1)}
              className={cx("rounded-full border px-4 py-1.5 text-sm", step === i + 1 ? "border-accent bg-accent-soft text-accent" : "border-border text-muted hover:text-text")}
            >
              {i + 1}. {t(key)}
            </button>
          </li>
        ))}
      </ol>

      {step === 1 && (
        <Card title={t("quiz.settings")}>
          <div className="grid gap-4 md:grid-cols-2">
            <Input label={t("common.title")} value={settings.title} onChange={(e) => set("title", e.target.value)} maxLength={200} className="md:col-span-2" />
            <Textarea label={t("common.description")} value={settings.description} onChange={(e) => set("description", e.target.value)} className="md:col-span-2" />
            <Select label={t("common.category")} value={settings.category ?? ""} onChange={(e) => set("category", e.target.value ? Number(e.target.value) : null)}>
              <option value="">—</option>
              {categories.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </Select>
            <Select label={t("quiz.visibility")} value={settings.visibility} onChange={(e) => set("visibility", e.target.value as Settings["visibility"])}>
              <option value="private">{t("quiz.visibility.private")}</option>
              <option value="unlisted">{t("quiz.visibility.unlisted")}</option>
              <option value="public">{t("quiz.visibility.public")}</option>
            </Select>
            <Input type="number" min={1} max={20} label={t("quiz.questions_per_attempt")} hint={t("quiz.max_note")}
              value={settings.questions_per_attempt} onChange={(e) => set("questions_per_attempt", Math.max(1, Math.min(20, Number(e.target.value) || 1)))} />
            <Input type="number" min={5} max={3600} label={t("quiz.default_time")} value={settings.default_question_time}
              onChange={(e) => set("default_question_time", Math.max(5, Number(e.target.value) || 30))} />
            <Input type="number" min={0} max={100} label={t("quiz.pass_percentage")} value={settings.pass_percentage}
              onChange={(e) => set("pass_percentage", Math.max(0, Math.min(100, Number(e.target.value) || 0)))} />
            <div className="space-y-1">
              <Toggle checked={settings.shuffle_questions} onChange={(v) => set("shuffle_questions", v)} label={t("quiz.shuffle_questions")} />
              <Toggle checked={settings.shuffle_options} onChange={(v) => set("shuffle_options", v)} label={t("quiz.shuffle_options")} />
              <Toggle checked={settings.show_answers_after} onChange={(v) => set("show_answers_after", v)} label={t("quiz.show_answers")} />
            </div>
          </div>
        </Card>
      )}

      {step === 2 && (
        <div className="space-y-5">
          {linksQ.loading && <Loading />}
          {!linksQ.loading && links.length === 0 && rounds.length === 0 && (
            <div className="rounded-2xl border border-dashed border-border p-10 text-center text-muted">{t("editor.empty")}</div>
          )}
          {groups.map(({ round, items }) =>
            round === null && items.length === 0 && rounds.length > 0 ? null : (
              <Card
                key={round?.id ?? "none"}
                title={
                  <span className="flex items-center gap-2">
                    {round ? round.title : t("editor.no_round")}
                    <Badge>{items.length}</Badge>
                  </span>
                }
                actions={
                  <>
                    <Button size="sm" variant="ghost" onClick={() => setEditor({ round: round?.id ?? null })}>+ {t("editor.add_question")}</Button>
                    {round && (
                      <>
                        <Button size="sm" variant="ghost" onClick={() => moveRound(round, -1)} aria-label="up">↑</Button>
                        <Button size="sm" variant="ghost" onClick={() => moveRound(round, 1)} aria-label="down">↓</Button>
                        <Button size="sm" variant="ghost" onClick={() => renameRound(round)}>{t("common.edit")}</Button>
                        <Button size="sm" variant="ghost" className="text-danger" onClick={() => deleteRound(round)}>{t("editor.delete_round")}</Button>
                      </>
                    )}
                  </>
                }
              >
                {items.length === 0 ? (
                  <p className="text-sm text-muted">{t("common.empty")}</p>
                ) : (
                  <ol className="space-y-2">
                    {items.map((link) => (
                      <li key={link.id} className="rounded-xl border border-border bg-surface-2 p-3">
                        <div className="flex flex-wrap items-start gap-3">
                          <span className="mt-0.5 w-6 text-sm font-bold text-muted">{links.indexOf(link) + 1}</span>
                          <div className="min-w-0 flex-1">
                            <p className="line-clamp-2 text-sm font-medium text-text">{link.text}</p>
                            <div className="mt-1 flex flex-wrap gap-1">
                              <Badge>{t(`question.type.${link.question_type}` as TranslationKey)}</Badge>
                              <Badge>{t(`question.difficulty.${link.difficulty}` as TranslationKey)}</Badge>
                              <Badge tone="accent">{link.effective_points} {t("common.points")}</Badge>
                              <Badge>{link.effective_time_limit} {t("common.seconds")}</Badge>
                            </div>
                          </div>
                          <div className="flex flex-wrap items-center gap-1">
                            <button className="rounded-lg px-2 py-1 text-muted hover:bg-surface hover:text-text" onClick={() => moveLink(link, -1)} aria-label="up">↑</button>
                            <button className="rounded-lg px-2 py-1 text-muted hover:bg-surface hover:text-text" onClick={() => moveLink(link, 1)} aria-label="down">↓</button>
                            {rounds.length > 0 && (
                              <select
                                aria-label={t("editor.move_to")}
                                className="h-8 rounded-lg border border-border bg-surface px-2 text-xs text-text"
                                value={link.round ?? ""}
                                onChange={(e) => moveToRound(link, e.target.value ? Number(e.target.value) : null)}
                              >
                                <option value="">{t("editor.no_round")}</option>
                                {rounds.map((r) => <option key={r.id} value={r.id}>{r.title}</option>)}
                              </select>
                            )}
                            <Button size="sm" variant="ghost" onClick={() => setPreview(link)}>{t("common.preview")}</Button>
                            <Button size="sm" variant="ghost" onClick={() => setEditor({ link })}>{t("common.edit")}</Button>
                            <Button size="sm" variant="ghost" onClick={() => duplicateLink(link)}>{t("common.duplicate")}</Button>
                            <Button size="sm" variant="ghost" className="text-danger" onClick={() => removeLink(link)}>✕</Button>
                          </div>
                        </div>
                        <details className="mt-2 ps-9">
                          <summary className="cursor-pointer text-xs text-muted">{t("editor.points_override")} / {t("editor.time_override")}</summary>
                          <div className="mt-2 flex flex-wrap gap-3">
                            <input type="number" min={1} className="h-8 w-28 rounded-lg border border-border bg-surface px-2 text-xs text-text"
                              placeholder={String(link.points)} defaultValue={link.points_override ?? ""} aria-label={t("editor.points_override")}
                              onBlur={(e) => overrideLink(link, { points_override: e.target.value ? Number(e.target.value) : null })} />
                            <input type="number" min={5} className="h-8 w-28 rounded-lg border border-border bg-surface px-2 text-xs text-text"
                              placeholder={`${link.time_limit ?? settings.default_question_time}s`} defaultValue={link.time_limit_override ?? ""}
                              aria-label={t("editor.time_override")}
                              onBlur={(e) => overrideLink(link, { time_limit_override: e.target.value ? Number(e.target.value) : null })} />
                          </div>
                        </details>
                      </li>
                    ))}
                  </ol>
                )}
              </Card>
            ),
          )}
        </div>
      )}

      {step === 3 && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card title={t("editor.ready")}>
            <ul className="space-y-2 text-sm">
              <li className={settings.title.trim() ? "text-success" : "text-danger"}>{settings.title.trim() ? "✓" : "✗"} {t("common.title")}</li>
              <li className={links.length ? "text-success" : "text-danger"}>{links.length ? "✓" : "✗"} {links.length} {t("common.questions").toLowerCase()}</li>
              <li className="text-muted">• {t("quiz.questions_per_attempt")}: {Math.min(settings.questions_per_attempt, links.length || settings.questions_per_attempt)} / 20</li>
              <li className="text-muted">• {t("quiz.visibility")}: {t(`quiz.visibility.${settings.visibility}`)}</li>
            </ul>
            <p className="mt-4 text-sm text-muted">{t("editor.publish_hint")}</p>
            <div className="mt-4 flex gap-2">
              {quiz.status === "published" ? (
                <Button variant="secondary" onClick={() => publish(false)}>{t("quiz.unpublish")}</Button>
              ) : (
                <Button onClick={() => publish(true)} disabled={!links.length}>{t("quiz.publish")}</Button>
              )}
              <Button variant="secondary" onClick={() => setAssignOpen(true)}>{t("quiz.assign")}</Button>
              <Link to={`/creator/analytics/${quizId}`}><Button variant="ghost">{t("nav.analytics")}</Button></Link>
            </div>
          </Card>
        </div>
      )}

      <BottomActionPanel
        onAddQuestion={() => setEditor({ round: null })}
        onNewRound={newRound}
        onQuestionBank={() => setBankOpen(true)}
        onCsvImport={() => setImportFmt("csv")}
        onJsonImport={() => setImportFmt("json")}
        onJsonExport={exportJson}
        onSave={() => void save().then((ok) => ok && toast.success(t("common.saved")))}
        onBack={() => setStep(step - 1)}
        onNext={async () => (await save()) && setStep(step + 1)}
        canBack={step > 1}
        canNext={step < 3}
        saving={saving}
        dirty={dirty}
        exporting={exporting}
        step={step}
        totalSteps={3}
      />

      <QuestionForm
        open={!!editor}
        title={editor?.link ? t("question.edit") : t("question.new")}
        initial={editor?.link ? toDraft(editor.link) : emptyDraft()}
        questionId={editor?.link?.question_id}
        onClose={() => setEditor(null)}
        onSave={saveQuestion}
      />
      <BankPicker open={bankOpen} onClose={() => setBankOpen(false)} quizId={quizId} rounds={rounds} onAdded={reloadAll} />
      <ImportWizard
        open={!!importFmt}
        format={importFmt ?? "csv"}
        quizId={quizId}
        onClose={() => setImportFmt(null)}
        onImported={() => {
          reloadAll();
          if (step !== 2) setStep(2);
        }}
      />
      <PreviewModal link={preview} onClose={() => setPreview(null)} />
      <AssignModal open={assignOpen} quizId={quizId} onClose={() => setAssignOpen(false)} />
    </div>
  );
}

function PreviewModal({ link, onClose }: { link: QuizQuestionLink | null; onClose: () => void }) {
  const { t } = usePreferences();
  return (
    <Modal open={!!link} onClose={onClose} title={t("common.preview")}>
      {link && (
        <div>
          <p className="whitespace-pre-line text-lg font-semibold text-text">{link.text}</p>
          {(link.image || link.image_url) && <img src={link.image ?? link.image_url} alt="" className="my-3 max-h-60 rounded-xl" />}
          <ul className="mt-4 grid gap-2">
            {link.options.map((o, i) => (
              <li key={o.id ?? i} className={cx("rounded-xl border px-3 py-2 text-sm", o.is_correct ? "border-success/50 bg-success/10 text-text" : "border-border text-text")}>
                {String.fromCharCode(65 + i)}. {o.text}
              </li>
            ))}
          </ul>
          {link.explanation && <p className="mt-3 text-sm text-muted">{link.explanation}</p>}
        </div>
      )}
    </Modal>
  );
}

function AssignModal({ open, quizId, onClose }: { open: boolean; quizId: number; onClose: () => void }) {
  const { t } = usePreferences();
  const toast = useToast();
  const [emails, setEmails] = useState("");
  const [due, setDue] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true);
    try {
      const list = emails.split(/[\s,;]+/).map((e) => e.trim()).filter(Boolean);
      const res = await quizApi.assign(quizId, list, due ? new Date(due).toISOString() : null);
      toast.success(t("quiz.assigned_ok", { count: res.assigned }));
      if (res.unknown_emails.length) toast.error(res.unknown_emails.join(", "));
      onClose();
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal open={open} onClose={onClose} title={t("quiz.assign")}
      footer={<><Button variant="secondary" onClick={onClose}>{t("common.cancel")}</Button><Button onClick={submit} loading={busy}>{t("common.confirm")}</Button></>}>
      <div className="space-y-4">
        <Textarea label={t("quiz.assign_emails")} value={emails} onChange={(e) => setEmails(e.target.value)} rows={5} />
        <Input type="datetime-local" label={t("common.date")} value={due} onChange={(e) => setDue(e.target.value)} />
      </div>
    </Modal>
  );
}
