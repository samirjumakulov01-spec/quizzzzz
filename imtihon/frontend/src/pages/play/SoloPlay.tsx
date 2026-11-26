import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Button, cx, ErrorState, Loading } from "../../components/ui";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useToast } from "../../contexts/ToastContext";
import { useCountdown } from "../../hooks/useCountdown";
import { errorMessage } from "../../services/api";
import { attemptApi } from "../../services/endpoints";
import type { Attempt, LiveQuestion } from "../../types";

export function TimerRing({ left, total }: { left: number; total: number }) {
  const pct = total ? Math.max(0, Math.min(1, left / total)) : 0;
  const r = 26;
  const c = 2 * Math.PI * r;
  const danger = left <= 5;
  return (
    <div className="relative h-16 w-16" role="timer" aria-live="off">
      <svg viewBox="0 0 64 64" className="h-16 w-16 -rotate-90">
        <circle cx="32" cy="32" r={r} fill="none" stroke="var(--border)" strokeWidth="5" />
        <circle cx="32" cy="32" r={r} fill="none" stroke={danger ? "var(--danger)" : "var(--accent)"} strokeWidth="5" strokeLinecap="round"
          strokeDasharray={c} strokeDashoffset={c * (1 - pct)} style={{ transition: "stroke-dashoffset .2s linear" }} />
      </svg>
      <span className={cx("absolute inset-0 grid place-items-center text-lg font-bold tabular-nums", danger ? "text-danger" : "text-text")}>
        {Math.ceil(left)}
      </span>
    </div>
  );
}

export default function SoloPlay() {
  const { attemptId } = useParams();
  const id = Number(attemptId);
  const { t } = usePreferences();
  const toast = useToast();
  const navigate = useNavigate();
  const [question, setQuestion] = useState<LiveQuestion | null>(null);
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const [selected, setSelected] = useState<number[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const autoSubmitted = useRef<number | null>(null);
  const left = useCountdown(null, null, question?.remaining_seconds);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await attemptApi.current(id);
      setAttempt(data.attempt);
      if (data.finished) {
        navigate(`/attempts/${id}/result`, { replace: true });
        return;
      }
      setQuestion(data.question ?? null);
      setSelected([]);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [id, navigate]);

  useEffect(() => {
    void load();
  }, [load]);

  const submit = useCallback(
    async (skip = false) => {
      if (!question || submitting) return;
      setSubmitting(true);
      try {
        const res = await attemptApi.answer(id, question.attempt_question, skip ? [] : selected, skip);
        if (res.is_late) toast.show(t("play.late"));
        await load();
      } catch (err) {
        // e.g. already answered (409) -> just move on
        toast.error(errorMessage(err));
        await load();
      } finally {
        setSubmitting(false);
      }
    },
    [question, submitting, id, selected, load, toast, t],
  );

  // When the server-side timer runs out, move on (server already enforces it).
  useEffect(() => {
    if (question && left <= 0 && autoSubmitted.current !== question.attempt_question) {
      autoSubmitted.current = question.attempt_question;
      void submit(selected.length === 0);
    }
  }, [left, question, selected.length, submit]);

  const finish = async () => {
    if (!window.confirm(t("play.finish_confirm"))) return;
    try {
      await attemptApi.finish(id);
      navigate(`/attempts/${id}/result`, { replace: true });
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const toggle = (optionId: number) => {
    if (!question) return;
    if (question.question_type === "multiple") {
      setSelected((s) => (s.includes(optionId) ? s.filter((x) => x !== optionId) : [...s, optionId]));
    } else {
      setSelected([optionId]);
    }
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!question || e.target instanceof HTMLInputElement) return;
      const n = Number(e.key);
      if (n >= 1 && n <= question.options.length) toggle(question.options[n - 1].id);
      if (e.key === "Enter" && selected.length) void submit();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  if (loading && !question) return <div className="min-h-screen bg-bg"><Loading /></div>;
  if (error) return <div className="mx-auto max-w-xl p-8"><ErrorState message={error} onRetry={load} /></div>;
  if (!question || !attempt) return null;

  return (
    <div className="flex min-h-screen flex-col bg-bg">
      <header className="flex items-center justify-between gap-4 border-b border-border bg-surface px-4 py-3 sm:px-8">
        <Link to="/attempts" className="truncate text-sm font-semibold text-text">{attempt.quiz_title}</Link>
        <div className="flex items-center gap-3">
          <span className="text-sm text-muted">{t("play.question_of", { current: question.index + 1, total: question.total })}</span>
          <Button variant="ghost" size="sm" onClick={finish}>{t("play.finish")}</Button>
        </div>
      </header>
      <div className="h-1 bg-surface-2">
        <div className="h-1 bg-accent transition-all" style={{ width: `${(question.index / question.total) * 100}%` }} />
      </div>
      <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col px-4 py-8">
        <div className="mb-6 flex items-start justify-between gap-6">
          <div>
            <h1 className="whitespace-pre-line text-xl font-semibold leading-relaxed text-text sm:text-2xl">{question.text}</h1>
            <p className="mt-2 text-sm text-muted">
              {question.points} {t("common.points")}
              {question.question_type === "multiple" && ` · ${t("play.select_multiple")}`}
            </p>
          </div>
          <TimerRing left={left} total={question.time_limit} />
        </div>
        {question.image && <img src={question.image} alt="" className="mb-6 max-h-80 w-full rounded-2xl border border-border object-contain" />}
        <div className="grid gap-3 sm:grid-cols-2">
          {question.options.map((o, i) => {
            const active = selected.includes(o.id);
            return (
              <button
                key={o.id}
                onClick={() => toggle(o.id)}
                aria-pressed={active}
                className={cx(
                  "flex items-center gap-3 rounded-2xl border-2 p-4 text-start transition",
                  active ? "border-accent bg-accent-soft" : "border-border bg-surface hover:border-accent/50",
                )}
              >
                <span className={cx("grid h-8 w-8 shrink-0 place-items-center rounded-lg text-sm font-bold", active ? "bg-accent text-on-accent" : "bg-surface-2 text-muted")}>
                  {String.fromCharCode(65 + i)}
                </span>
                <span className="text-text">{o.text}</span>
              </button>
            );
          })}
        </div>
        <div className="mt-8 flex justify-between gap-3">
          <Button variant="ghost" onClick={() => submit(true)} disabled={submitting}>{t("play.skip")}</Button>
          <Button size="lg" onClick={() => submit()} loading={submitting} disabled={!selected.length}>{t("play.submit")}</Button>
        </div>
      </main>
    </div>
  );
}
