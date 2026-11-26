import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Badge, Button, Card, Input, PageHeader } from "../../components/ui";
import { useAuth } from "../../contexts/AuthContext";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useToast } from "../../contexts/ToastContext";
import { useAsync } from "../../hooks/useAsync";
import { formatDate } from "../../i18n";
import { errorMessage } from "../../services/api";
import { roomApi } from "../../services/endpoints";

export default function MultiplayerHome() {
  const { t, language } = usePreferences();
  const { user } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const [code, setCode] = useState("");
  const [nickname, setNickname] = useState(user?.username ?? "");
  const [busy, setBusy] = useState(false);
  const mine = useAsync(() => roomApi.mine(), []);

  const join = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const room = await roomApi.join(code.trim().toUpperCase(), nickname);
      navigate(`/multiplayer/${room.code}`);
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader title={t("mp.title")} />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title={t("mp.join")}>
          <form onSubmit={join} className="space-y-4">
            <Input label={t("mp.code")} required maxLength={8} value={code} onChange={(e) => setCode(e.target.value.toUpperCase())}
              className="[&_input]:text-center [&_input]:font-mono [&_input]:text-2xl [&_input]:tracking-[0.4em] [&_input]:h-14" />
            <Input label={t("mp.nickname")} maxLength={40} value={nickname} onChange={(e) => setNickname(e.target.value)} />
            <Button type="submit" className="w-full" size="lg" loading={busy}>{t("mp.join_btn")}</Button>
          </form>
        </Card>
        <Card title={t("mp.host")}>
          <p className="mb-4 text-sm text-muted">{t("quiz.host_live")} → <Link className="text-accent hover:underline" to="/quizzes">{t("nav.browse")}</Link></p>
          {mine.data && mine.data.length > 0 && (
            <ul className="divide-y divide-border">
              {mine.data.map((r) => (
                <li key={r.code} className="flex items-center justify-between gap-3 py-2 text-sm">
                  <Link to={`/multiplayer/${r.code}`} className="font-mono font-bold text-accent">{r.code}</Link>
                  <span className="min-w-0 flex-1 truncate text-text">{r.quiz}</span>
                  <Badge>{r.status}</Badge>
                  <span className="text-xs text-muted">{formatDate(r.created_at, language)}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}
