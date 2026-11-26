import { useState } from "react";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useToast } from "../../contexts/ToastContext";
import { useAsync, useDebounced } from "../../hooks/useAsync";
import type { TranslationKey } from "../../i18n";
import { errorMessage } from "../../services/api";
import { questionApi, quizApi } from "../../services/endpoints";
import type { Round } from "../../types";
import { Badge, Button, Input, Loading, Modal, Pagination, Select } from "../ui";

interface Props {
  open: boolean;
  onClose: () => void;
  quizId: number;
  rounds: Round[];
  onAdded: () => void;
}

/** Pick existing bank questions (not yet in this quiz) and add them. */
export default function BankPicker({ open, onClose, quizId, rounds, onAdded }: Props) {
  const { t } = usePreferences();
  const toast = useToast();
  const [search, setSearch] = useState("");
  const [difficulty, setDifficulty] = useState("");
  const [topic, setTopic] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [round, setRound] = useState("");
  const [busy, setBusy] = useState(false);
  const q = useDebounced(search);
  const topics = useAsync(() => (open ? questionApi.topics() : Promise.resolve([])), [open]);
  const list = useAsync(
    () => (open ? questionApi.list({ search: q, difficulty, topic, page, page_size: 25, not_in_quiz: quizId }) : Promise.resolve(null)),
    [open, q, difficulty, topic, page, quizId],
  );

  const toggle = (id: number) =>
    setSelected((s) => {
      const next = new Set(s);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const add = async () => {
    setBusy(true);
    try {
      const res = await quizApi.addQuestions(quizId, [...selected], round ? Number(round) : null);
      toast.success(t("bank.added", { count: res.added }));
      setSelected(new Set());
      onAdded();
      onClose();
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      wide
      title={t("editor.question_bank")}
      footer={
        <>
          <span className="me-auto self-center text-sm text-muted">{t("common.selected", { count: selected.size })}</span>
          {rounds.length > 0 && (
            <Select value={round} onChange={(e) => setRound(e.target.value)} aria-label={t("quiz.round_optional")}>
              <option value="">{t("editor.no_round")}</option>
              {rounds.map((r) => <option key={r.id} value={r.id}>{r.title}</option>)}
            </Select>
          )}
          <Button variant="secondary" onClick={onClose}>{t("common.cancel")}</Button>
          <Button onClick={add} disabled={!selected.size} loading={busy}>{t("bank.add_to_quiz")}</Button>
        </>
      }
    >
      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        <Input placeholder={t("common.search")} value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
        <Select value={difficulty} onChange={(e) => { setDifficulty(e.target.value); setPage(1); }} aria-label={t("bank.filter_difficulty")}>
          <option value="">{t("bank.filter_difficulty")}: {t("common.all")}</option>
          {(["easy", "medium", "hard"] as const).map((d) => <option key={d} value={d}>{t(`question.difficulty.${d}`)}</option>)}
        </Select>
        <Select value={topic} onChange={(e) => { setTopic(e.target.value); setPage(1); }} aria-label={t("bank.filter_topic")}>
          <option value="">{t("bank.filter_topic")}: {t("common.all")}</option>
          {topics.data?.map((tp) => <option key={tp.topic} value={tp.topic}>{tp.topic} ({tp.count})</option>)}
        </Select>
      </div>
      {list.loading ? <Loading /> : list.data && (
        <>
          <ul className="divide-y divide-border rounded-xl border border-border">
            {list.data.results.map((qq) => (
              <li key={qq.id}>
                <label className="flex cursor-pointer items-start gap-3 px-3 py-2.5 hover:bg-surface-2">
                  <input type="checkbox" className="mt-1 h-4 w-4" checked={selected.has(qq.id)} onChange={() => toggle(qq.id)} />
                  <span className="min-w-0 flex-1">
                    <span className="line-clamp-2 text-sm text-text">{qq.text}</span>
                    <span className="mt-1 flex flex-wrap gap-1">
                      <Badge>{t(`question.type.${qq.question_type}` as TranslationKey)}</Badge>
                      <Badge>{t(`question.difficulty.${qq.difficulty}` as TranslationKey)}</Badge>
                      {qq.topic && <Badge tone="accent">{qq.topic}</Badge>}
                    </span>
                  </span>
                </label>
              </li>
            ))}
            {!list.data.results.length && <li className="p-6 text-center text-sm text-muted">{t("common.empty")}</li>}
          </ul>
          <Pagination page={page} count={list.data.count} pageSize={25} onPage={setPage} />
        </>
      )}
    </Modal>
  );
}
