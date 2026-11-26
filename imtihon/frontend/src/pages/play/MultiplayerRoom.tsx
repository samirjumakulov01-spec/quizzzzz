import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Badge, Button, cx, Loading } from "../../components/ui";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useToast } from "../../contexts/ToastContext";
import { useCountdown } from "../../hooks/useCountdown";
import { useRoomSocket } from "../../hooks/useRoomSocket";
import type { LeaderboardEntry } from "../../types";
import { TimerRing } from "./SoloPlay";

function Leaderboard({ rows, highlight }: { rows: LeaderboardEntry[]; highlight?: number }) {
  return (
    <ol className="space-y-2">
      {rows.map((p, i) => (
        <li key={p.participant_id} className={cx("flex items-center gap-3 rounded-xl px-3 py-2", p.participant_id === highlight ? "bg-accent-soft" : "bg-surface-2")}>
          <span className="w-6 text-center font-bold text-muted">{i + 1}</span>
          <span className="flex-1 truncate font-medium text-text">{p.nickname}</span>
          <span className="tabular-nums font-bold text-text">{p.score}</span>
        </li>
      ))}
    </ol>
  );
}

export default function MultiplayerRoom() {
  const { code = "" } = useParams();
  const { t } = usePreferences();
  const toast = useToast();
  const { status, state, question, result, progress, finalBoard, answerAck, lastError, send } = useRoomSocket(code.toUpperCase());
  const [selected, setSelected] = useState<number[]>([]);
  const left = useCountdown(question?.deadline, question?.server_time);

  useEffect(() => setSelected([]), [question?.index]);
  useEffect(() => {
    if (lastError) toast.error(lastError);
  }, [lastError, toast]);

  if (status === "denied") {
    return (
      <div className="grid min-h-screen place-items-center p-6 text-center">
        <div>
          <p className="text-lg font-semibold text-text">{t("error.forbidden")}</p>
          <Link to="/multiplayer" className="mt-4 inline-block text-accent">{t("mp.join")}</Link>
        </div>
      </div>
    );
  }
  if (!state) return <div className="min-h-screen"><Loading /></div>;

  const isHost = !!state.is_host;
  const me = state.me?.participant_id;
  const answered = !!answerAck || !!state.answered;
  const board = finalBoard ?? result?.leaderboard ?? state.participants;

  return (
    <div className="flex min-h-screen flex-col bg-bg">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-surface px-4 py-3 sm:px-8">
        <div className="flex items-center gap-3">
          <Link to="/multiplayer" className="text-sm text-muted hover:text-text">←</Link>
          <span className="font-semibold text-text">{state.quiz.title}</span>
          <Badge tone="accent"><span className="font-mono tracking-widest">{state.code}</span></Badge>
        </div>
        <div className="flex items-center gap-2 text-sm">
          {status !== "open" && <Badge tone="warning">{status === "connecting" ? t("mp.connecting") : t("mp.disconnected")}</Badge>}
          {isHost && state.status === "lobby" && <Button onClick={() => send({ type: "start" })} disabled={!state.participants.length}>{t("mp.start")}</Button>}
          {isHost && state.status === "question" && <Button variant="secondary" onClick={() => send({ type: "end_question" })}>{t("mp.end_question")}</Button>}
          {isHost && state.status === "reveal" && <Button onClick={() => send({ type: "next" })}>{t("mp.next")}</Button>}
          {isHost && state.status !== "finished" && state.status !== "lobby" && <Button variant="ghost" onClick={() => send({ type: "finish" })}>{t("mp.finish")}</Button>}
        </div>
      </header>

      <main className="mx-auto grid w-full max-w-6xl flex-1 gap-6 px-4 py-8 lg:grid-cols-[1fr_320px]">
        <section>
          {state.status === "lobby" && (
            <div className="rounded-3xl border border-border bg-surface p-8 text-center">
              <p className="text-sm text-muted">{t("mp.share")}</p>
              <button
                className="mt-3 font-mono text-5xl font-black tracking-[0.3em] text-accent sm:text-6xl"
                onClick={() => navigator.clipboard?.writeText(state.code).then(() => toast.success(t("common.copied")))}
              >
                {state.code}
              </button>
              <p className="mt-6 text-muted">{isHost ? t("mp.players", { count: state.participants.length }) : t("mp.waiting")}</p>
              <ul className="mt-4 flex flex-wrap justify-center gap-2">
                {state.participants.map((p) => (
                  <li key={p.participant_id} className={cx("flex items-center gap-2 rounded-full border px-3 py-1 text-sm", p.connected ? "border-accent/40 text-text" : "border-border text-muted")}>
                    {p.nickname}
                    {isHost && p.participant_id !== me && (
                      <button className="text-xs text-danger hover:underline" onClick={() => send({ type: "kick", participant_id: p.participant_id })}>{t("mp.kick")}</button>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {(state.status === "question" || state.status === "reveal") && question && (
            <div>
              <div className="mb-4 flex items-start justify-between gap-4">
                <div>
                  <p className="text-sm text-muted">{t("play.question_of", { current: question.index + 1, total: question.total })}</p>
                  <h1 className="mt-1 whitespace-pre-line text-2xl font-semibold text-text">{question.text}</h1>
                </div>
                {state.status === "question" && <TimerRing left={left} total={question.time_limit} />}
              </div>
              {question.image && <img src={question.image} alt="" className="mb-4 max-h-72 w-full rounded-2xl object-contain" />}
              <div className="grid gap-3 sm:grid-cols-2">
                {question.options.map((o, i) => {
                  const isCorrect = result?.correct_option_ids.includes(o.id);
                  const picked = selected.includes(o.id);
                  const canPick = state.status === "question" && !answered && !!me;
                  return (
                    <button
                      key={o.id}
                      disabled={!canPick}
                      onClick={() => {
                        if (question.question_type === "multiple") setSelected((s) => (s.includes(o.id) ? s.filter((x) => x !== o.id) : [...s, o.id]));
                        else {
                          setSelected([o.id]);
                          send({ type: "answer", option_ids: [o.id] });
                        }
                      }}
                      className={cx(
                        "flex items-center gap-3 rounded-2xl border-2 p-5 text-start text-lg transition",
                        result ? (isCorrect ? "border-success bg-success/10" : picked ? "border-danger bg-danger/10" : "border-border opacity-60")
                          : picked ? "border-accent bg-accent-soft" : "border-border bg-surface hover:border-accent/50",
                      )}
                    >
                      <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-surface-2 font-bold text-muted">{String.fromCharCode(65 + i)}</span>
                      <span className="text-text">{o.text}</span>
                    </button>
                  );
                })}
              </div>
              {question.question_type === "multiple" && state.status === "question" && !answered && me && (
                <Button className="mt-4" disabled={!selected.length} onClick={() => send({ type: "answer", option_ids: selected })}>{t("play.submit")}</Button>
              )}
              <div className="mt-4 flex flex-wrap items-center gap-3 text-sm text-muted">
                {answered && state.status === "question" && <Badge tone="success">{t("mp.answer_sent")}</Badge>}
                {progress && <span>{t("mp.answered", progress)}</span>}
              </div>
              {result?.explanation && <p className="mt-4 rounded-xl bg-surface-2 px-4 py-3 text-sm text-muted">{result.explanation}</p>}
            </div>
          )}

          {state.status === "finished" && (
            <div className="rounded-3xl border border-border bg-surface p-8">
              <h1 className="mb-6 text-center text-3xl font-bold text-text">🏆 {t("mp.final")}</h1>
              <Leaderboard rows={board} highlight={me} />
            </div>
          )}
        </section>

        {state.status !== "finished" && (
          <aside className="rounded-3xl border border-border bg-surface p-5">
            <h2 className="mb-3 font-semibold text-text">{t("mp.leaderboard")}</h2>
            <Leaderboard rows={board} highlight={me} />
          </aside>
        )}
      </main>
    </div>
  );
}
