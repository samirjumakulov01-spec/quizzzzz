import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Badge, Button, Card, ErrorState, Input, Loading, PageHeader, Select, Toggle } from "../../components/ui";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useToast } from "../../contexts/ToastContext";
import { useAsync } from "../../hooks/useAsync";
import { errorMessage } from "../../services/api";
import { attemptApi, quizApi, resultApi, roomApi, roundApi } from "../../services/endpoints";

const MAX = 20;

export default function QuizDetail() {
  const { id } = useParams();
  const quizId = Number(id);
  const { t } = usePreferences();
  const toast = useToast();
  const navigate = useNavigate();
  const { data: quiz, loading, error, reload } = useAsync(() => quizApi.get(quizId), [quizId]);
  const board = useAsync(() => resultApi.leaderboard(quizId), [quizId]);
  const rounds = useAsync(() => (quiz?.is_owner ? roundApi.list(quizId) : Promise.resolve([])), [quiz?.is_owner, quizId]);
  const [count, setCount] = useState(10);
  const [round, setRound] = useState("");
  const [hostPlays, setHostPlays] = useState(false);
  const [busy, setBusy] = useState<"solo" | "live" | null>(null);

  useEffect(() => {
    if (quiz) setCount(Math.min(MAX, quiz.questions_per_attempt, Math.max(1, quiz.question_count ?? 1)));
  }, [quiz]);

  if (loading) return <Loading />;
  if (error || !quiz) return <ErrorState message={error ?? t("common.error")} onRetry={reload} />;
  const available = quiz.question_count ?? 0;
  const maxCount = Math.max(1, Math.min(MAX, available));

  const startSolo = async () => {
    setBusy("solo");
    try {
      const attempt = await attemptApi.start(quiz.id, count, round ? Number(round) : null);
      navigate(`/play/${attempt.id}`);
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };
  const hostLive = async () => {
    setBusy("live");
    try {
      const room = await roomApi.create(quiz.id, count, 50, hostPlays);
      navigate(`/multiplayer/${room.code}`);
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={quiz.title}
        subtitle={t("quiz.by", { name: quiz.owner.username })}
        actions={quiz.is_owner && <Link to={`/creator/quizzes/${quiz.id}/edit`}><Button variant="secondary">{t("common.edit")}</Button></Link>}
      />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <div className="mb-4 flex flex-wrap gap-2">
            {quiz.category_name && <Badge tone="accent">{quiz.category_name}</Badge>}
            <Badge>{available} {t("common.questions").toLowerCase()}</Badge>
            <Badge>{t("quiz.pass_percentage")}: {quiz.pass_percentage}%</Badge>
            {quiz.status !== "published" && <Badge tone="warning">{t(`quiz.status.${quiz.status}`)}</Badge>}
          </div>
          {quiz.description && <p className="whitespace-pre-line text-text">{quiz.description}</p>}
          <div className="mt-6 grid gap-4 rounded-2xl border border-border bg-surface-2 p-4 sm:grid-cols-2">
            <Input
              type="number"
              min={1}
              max={maxCount}
              label={t("quiz.choose_count")}
              value={count}
              onChange={(e) => setCount(Math.max(1, Math.min(maxCount, Number(e.target.value) || 1)))}
              hint={t("quiz.max_note")}
            />
            {rounds.data && rounds.data.length > 0 && (
              <Select label={t("quiz.round_optional")} value={round} onChange={(e) => setRound(e.target.value)}>
                <option value="">{t("common.all")}</option>
                {rounds.data.map((r) => <option key={r.id} value={r.id}>{r.title}</option>)}
              </Select>
            )}
          </div>
          <div className="mt-5 flex flex-wrap items-center gap-3">
            <Button size="lg" onClick={startSolo} loading={busy === "solo"} disabled={!available}>{t("quiz.play_solo")}</Button>
            <Button size="lg" variant="secondary" onClick={hostLive} loading={busy === "live"} disabled={!available}>{t("quiz.host_live")}</Button>
            <div className="min-w-[180px]"><Toggle checked={hostPlays} onChange={setHostPlays} label={t("mp.host_plays")} /></div>
          </div>
        </Card>
        <Card title={t("mp.leaderboard")}>
          {!board.data?.length ? (
            <p className="text-sm text-muted">{t("common.empty")}</p>
          ) : (
            <ol className="space-y-2">
              {board.data.map((row, i) => (
                <li key={row.username} className="flex items-center gap-3 text-sm">
                  <span className="w-5 font-bold text-muted">{i + 1}</span>
                  <span className="flex-1 truncate text-text">{row.username}</span>
                  <span className="tabular-nums font-semibold text-text">{row.percentage}%</span>
                </li>
              ))}
            </ol>
          )}
        </Card>
      </div>
    </div>
  );
}
