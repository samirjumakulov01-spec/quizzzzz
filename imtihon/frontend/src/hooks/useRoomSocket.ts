import { useCallback, useEffect, useRef, useState } from "react";
import { wsUrl } from "../services/api";
import type { LeaderboardEntry, RoomQuestion, RoomState } from "../types";

export interface QuestionResult {
  index: number;
  correct_option_ids: number[];
  explanation: string;
  leaderboard: LeaderboardEntry[];
}

type Status = "connecting" | "open" | "closed" | "denied";

/** Real-time room connection. All game state comes from the server. */
export function useRoomSocket(code: string) {
  const [status, setStatus] = useState<Status>("connecting");
  const [state, setState] = useState<RoomState | null>(null);
  const [question, setQuestion] = useState<RoomQuestion | null>(null);
  const [result, setResult] = useState<QuestionResult | null>(null);
  const [progress, setProgress] = useState<{ answered: number; total: number } | null>(null);
  const [finalBoard, setFinalBoard] = useState<LeaderboardEntry[] | null>(null);
  const [answerAck, setAnswerAck] = useState<{ accepted: boolean; is_late: boolean } | null>(null);
  const [lastError, setLastError] = useState<string | null>(null);
  const socket = useRef<WebSocket | null>(null);
  const retry = useRef(0);
  const stopped = useRef(false);

  const connect = useCallback(() => {
    setStatus("connecting");
    const ws = new WebSocket(wsUrl(`/ws/multiplayer/${code}/`));
    socket.current = ws;
    ws.onopen = () => {
      retry.current = 0;
      setStatus("open");
    };
    ws.onmessage = (ev) => {
      let msg: Record<string, unknown>;
      try {
        msg = JSON.parse(ev.data as string);
      } catch {
        return;
      }
      switch (msg.type) {
        case "state": {
          const s = msg.state as RoomState;
          setState(s);
          if (s.status === "question" && s.question) {
            setQuestion((prev) => (prev?.index === s.question!.index ? prev : s.question!));
          }
          break;
        }
        case "question":
          setQuestion(msg.question as RoomQuestion);
          setResult(null);
          setProgress(null);
          setAnswerAck(null);
          break;
        case "answer_ack":
          setAnswerAck({ accepted: Boolean(msg.accepted), is_late: Boolean(msg.is_late) });
          break;
        case "answer_progress":
          setProgress({ answered: Number(msg.answered), total: Number(msg.total) });
          break;
        case "question_result":
          setResult(msg.result as QuestionResult);
          break;
        case "finished":
          setFinalBoard(msg.leaderboard as LeaderboardEntry[]);
          break;
        case "error":
          setLastError(String(msg.detail ?? "Error"));
          break;
      }
    };
    ws.onclose = (ev) => {
      socket.current = null;
      if (ev.code === 4401 || ev.code === 4403) {
        setStatus("denied");
        return;
      }
      setStatus("closed");
      if (!stopped.current) {
        const delay = Math.min(10_000, 500 * 2 ** retry.current++);
        window.setTimeout(() => !stopped.current && connect(), delay);
      }
    };
  }, [code]);

  useEffect(() => {
    stopped.current = false;
    connect();
    const ping = window.setInterval(() => socket.current?.readyState === 1 && socket.current.send('{"type":"ping"}'), 25_000);
    return () => {
      stopped.current = true;
      window.clearInterval(ping);
      socket.current?.close();
    };
  }, [connect]);

  const send = useCallback((payload: Record<string, unknown>) => {
    setLastError(null);
    if (socket.current?.readyState === WebSocket.OPEN) socket.current.send(JSON.stringify(payload));
  }, []);

  return { status, state, question, result, progress, finalBoard, answerAck, lastError, send };
}
