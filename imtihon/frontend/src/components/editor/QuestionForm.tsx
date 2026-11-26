import { useEffect, useState } from "react";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useToast } from "../../contexts/ToastContext";
import { errorMessage } from "../../services/api";
import { aiApi, questionApi } from "../../services/endpoints";
import type { AnswerOption, Difficulty, QuestionDraft, QuestionType } from "../../types";
import { Button, cx, Input, Modal, Select, Textarea } from "../ui";

export function emptyDraft(type: QuestionType = "single"): QuestionDraft {
  return {
    question_type: type,
    text: "",
    explanation: "",
    difficulty: "medium",
    points: 1,
    time_limit: null,
    topic: "",
    tags: [],
    image_url: "",
    options:
      type === "true_false"
        ? [{ text: "True", is_correct: true }, { text: "False", is_correct: false }]
        : [0, 1, 2, 3].map((i) => ({ text: "", is_correct: i === 0 })),
  };
}

/** Copy only real question fields (links/rows carry extra keys such as their own id). */
export function toDraft(q: Partial<QuestionDraft> & { options?: AnswerOption[] }): QuestionDraft {
  const base = emptyDraft(q.question_type ?? "single");
  return {
    question_type: q.question_type ?? base.question_type,
    text: q.text ?? "",
    explanation: q.explanation ?? "",
    difficulty: q.difficulty ?? base.difficulty,
    points: q.points ?? 1,
    time_limit: q.time_limit ?? null,
    topic: q.topic ?? "",
    tags: q.tags ?? [],
    image_url: q.image_url ?? "",
    options: (q.options ?? []).map((o) => ({ id: o.id, text: o.text, is_correct: !!o.is_correct })),
  };
}

/** Client-side mirror of the backend rules (the backend re-validates everything). */
export function validateDraft(d: QuestionDraft, t: ReturnType<typeof usePreferences>["t"]): string[] {
  const errors: string[] = [];
  if (!d.text.trim()) errors.push(t("question.text"));
  const opts = d.options.filter((o) => o.text.trim());
  if (opts.length < 2) errors.push(t("question.options"));
  const correct = opts.filter((o) => o.is_correct).length;
  if (correct === 0 || (d.question_type !== "multiple" && correct !== 1)) errors.push(t("question.correct"));
  return errors;
}

interface Props {
  open: boolean;
  initial: QuestionDraft | null;
  title: string;
  onClose: () => void;
  onSave: (draft: QuestionDraft) => Promise<void>;
  /** existing bank question id: enables image upload */
  questionId?: number;
}

export default function QuestionForm({ open, initial, title, onClose, onSave, questionId }: Props) {
  const { t, language } = usePreferences();
  const toast = useToast();
  const [draft, setDraft] = useState<QuestionDraft>(initial ?? emptyDraft());
  const [saving, setSaving] = useState(false);
  const [aiBusy, setAiBusy] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);

  useEffect(() => {
    if (open) {
      setDraft(initial ?? emptyDraft());
      setErrors([]);
    }
  }, [open, initial]);

  const set = <K extends keyof QuestionDraft>(key: K, value: QuestionDraft[K]) => setDraft((d) => ({ ...d, [key]: value }));
  const setOption = (i: number, patch: Partial<AnswerOption>) =>
    setDraft((d) => ({ ...d, options: d.options.map((o, j) => (j === i ? { ...o, ...patch } : o)) }));
  const markCorrect = (i: number) =>
    setDraft((d) => ({
      ...d,
      options: d.options.map((o, j) =>
        d.question_type === "multiple" ? (j === i ? { ...o, is_correct: !o.is_correct } : o) : { ...o, is_correct: j === i },
      ),
    }));
  const moveOption = (i: number, dir: -1 | 1) =>
    setDraft((d) => {
      const opts = [...d.options];
      const j = i + dir;
      if (j < 0 || j >= opts.length) return d;
      [opts[i], opts[j]] = [opts[j], opts[i]];
      return { ...d, options: opts };
    });
  const changeType = (type: QuestionType) =>
    setDraft((d) => {
      if (type === "true_false") {
        return { ...d, question_type: type, options: [{ text: t("question.true"), is_correct: true }, { text: t("question.false"), is_correct: false }] };
      }
      let options = d.options;
      if (type === "single") {
        let seen = false;
        options = options.map((o) => {
          const keep = o.is_correct && !seen;
          if (keep) seen = true;
          return { ...o, is_correct: keep };
        });
      }
      return { ...d, question_type: type, options };
    });

  const save = async () => {
    const clean = { ...draft, options: draft.options.filter((o) => o.text.trim()) };
    const errs = validateDraft(clean, t);
    setErrors(errs);
    if (errs.length) return;
    setSaving(true);
    try {
      await onSave(clean);
    } catch (err) {
      setErrors([errorMessage(err)]);
    } finally {
      setSaving(false);
    }
  };

  const aiSuggest = async () => {
    setAiBusy(true);
    try {
      const res = await aiApi.suggest(draft, language);
      setDraft((d) => ({ ...toDraft(res.question), id: d.id }));
      if (res.notice) toast.show(res.notice);
      if (res.review_notes.length) setErrors(res.review_notes);
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setAiBusy(false);
    }
  };

  const uploadImage = async (file: File) => {
    if (!questionId) return;
    try {
      const q = await questionApi.uploadImage(questionId, file);
      toast.success(t("common.saved"));
      if (q.image) set("image_url", "");
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={title}
      wide
      footer={
        <>
          <Button variant="ghost" onClick={aiSuggest} loading={aiBusy}>✦ {t("ai.suggest")}</Button>
          <div className="flex-1" />
          <Button variant="secondary" onClick={onClose}>{t("common.cancel")}</Button>
          <Button onClick={save} loading={saving}>{t("common.save")}</Button>
        </>
      }
    >
      <div className="grid gap-5 lg:grid-cols-[1fr_280px]">
        <div className="space-y-4">
          <Textarea label={t("question.text")} value={draft.text} onChange={(e) => set("text", e.target.value)} autoFocus rows={3} />
          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <span className="text-sm font-medium text-text">{t("question.options")}</span>
              <span className="text-xs text-muted">{t("question.correct")}</span>
            </div>
            <ul className="space-y-2">
              {draft.options.map((o, i) => (
                <li key={i} className={cx("flex items-center gap-2 rounded-xl border p-2", o.is_correct ? "border-success/50 bg-success/5" : "border-border")}>
                  <span className="w-6 text-center text-sm font-bold text-muted">{String.fromCharCode(65 + i)}</span>
                  <input
                    className="h-9 min-w-0 flex-1 rounded-lg border border-border bg-surface-2 px-3 text-sm text-text focus:border-accent focus:outline-none"
                    value={o.text}
                    placeholder={t("question.option_n", { n: i + 1 })}
                    disabled={draft.question_type === "true_false"}
                    onChange={(e) => setOption(i, { text: e.target.value })}
                  />
                  <input
                    type={draft.question_type === "multiple" ? "checkbox" : "radio"}
                    name="correct"
                    aria-label={t("question.correct")}
                    checked={o.is_correct}
                    onChange={() => markCorrect(i)}
                    className="h-5 w-5 accent-[var(--success)]"
                  />
                  {draft.question_type !== "true_false" && (
                    <>
                      <button type="button" className="px-1 text-muted hover:text-text" onClick={() => moveOption(i, -1)} aria-label="up">↑</button>
                      <button type="button" className="px-1 text-muted hover:text-text" onClick={() => moveOption(i, 1)} aria-label="down">↓</button>
                      <button type="button" className="px-1 text-danger" disabled={draft.options.length <= 2}
                        onClick={() => set("options", draft.options.filter((_, j) => j !== i))} aria-label={t("common.delete")}>✕</button>
                    </>
                  )}
                </li>
              ))}
            </ul>
            {draft.question_type !== "true_false" && draft.options.length < 10 && (
              <Button variant="ghost" size="sm" className="mt-2" onClick={() => set("options", [...draft.options, { text: "", is_correct: false }])}>
                + {t("question.add_option")}
              </Button>
            )}
          </div>
          <Textarea label={t("question.explanation")} value={draft.explanation} onChange={(e) => set("explanation", e.target.value)} rows={2} />
          {errors.length > 0 && (
            <ul role="alert" className="list-inside list-disc rounded-xl bg-danger/10 px-4 py-2 text-sm text-danger">
              {errors.map((e) => <li key={e}>{e}</li>)}
            </ul>
          )}
        </div>
        <div className="space-y-4">
          <Select label={t("question.type")} value={draft.question_type} onChange={(e) => changeType(e.target.value as QuestionType)}>
            <option value="single">{t("question.type.single")}</option>
            <option value="multiple">{t("question.type.multiple")}</option>
            <option value="true_false">{t("question.type.true_false")}</option>
          </Select>
          <Select label={t("question.difficulty")} value={draft.difficulty} onChange={(e) => set("difficulty", e.target.value as Difficulty)}>
            <option value="easy">{t("question.difficulty.easy")}</option>
            <option value="medium">{t("question.difficulty.medium")}</option>
            <option value="hard">{t("question.difficulty.hard")}</option>
          </Select>
          <div className="grid grid-cols-2 gap-3">
            <Input type="number" min={1} max={1000} label={t("question.points")} value={draft.points}
              onChange={(e) => set("points", Math.max(1, Number(e.target.value) || 1))} />
            <Input type="number" min={5} max={3600} label={t("question.timer")} value={draft.time_limit ?? ""} placeholder="—"
              onChange={(e) => set("time_limit", e.target.value ? Number(e.target.value) : null)} />
          </div>
          <Input label={t("question.topic")} value={draft.topic} onChange={(e) => set("topic", e.target.value)} />
          <Input label={t("question.tags")} value={draft.tags.join(", ")}
            onChange={(e) => set("tags", e.target.value.split(",").map((s) => s.trim()).filter(Boolean))} />
          <Input label={t("question.image_url")} type="url" value={draft.image_url} onChange={(e) => set("image_url", e.target.value)} placeholder="https://…" />
          {questionId && (
            <label className="block text-sm">
              <span className="mb-1.5 block font-medium text-text">{t("question.upload_image")}</span>
              <input type="file" accept="image/png,image/jpeg,image/gif,image/webp" className="text-xs text-muted"
                onChange={(e) => e.target.files?.[0] && uploadImage(e.target.files[0])} />
            </label>
          )}
        </div>
      </div>
    </Modal>
  );
}
