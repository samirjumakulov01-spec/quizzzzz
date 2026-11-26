import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Button, Input } from "../../components/ui";
import { useT } from "../../contexts/PreferencesContext";
import AuthLayout from "../../layouts/AuthLayout";
import { errorMessage } from "../../services/api";
import { authApi } from "../../services/endpoints";

export default function ResetPassword() {
  const t = useT();
  const [params] = useSearchParams();
  const [password, setPassword] = useState("");
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await authApi.confirmReset(params.get("uid") ?? "", params.get("token") ?? "", password);
      setDone(true);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthLayout title={t("auth.set_password")}>
      {done ? (
        <p className="rounded-lg bg-success/10 px-3 py-3 text-sm text-success">{t("auth.reset_done")}</p>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <Input label={t("auth.new_password")} type="password" minLength={8} required value={password}
            onChange={(e) => setPassword(e.target.value)} hint={t("auth.password_hint")} autoComplete="new-password" />
          {error && <p role="alert" className="text-sm text-danger">{error}</p>}
          <Button type="submit" className="w-full" loading={busy}>{t("auth.set_password")}</Button>
        </form>
      )}
      <Link to="/login" className="mt-4 block text-center text-sm text-accent hover:underline">{t("auth.login")}</Link>
    </AuthLayout>
  );
}
