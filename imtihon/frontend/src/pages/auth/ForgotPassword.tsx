import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Button, Input } from "../../components/ui";
import { useT } from "../../contexts/PreferencesContext";
import AuthLayout from "../../layouts/AuthLayout";
import { errorMessage } from "../../services/api";
import { authApi } from "../../services/endpoints";

export default function ForgotPassword() {
  const t = useT();
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await authApi.requestReset(email);
      setSent(true);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthLayout title={t("auth.reset_title")}>
      {sent ? (
        <p className="rounded-lg bg-success/10 px-3 py-3 text-sm text-success">{t("auth.reset_sent")}</p>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <Input label={t("auth.email")} type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          {error && <p role="alert" className="text-sm text-danger">{error}</p>}
          <Button type="submit" className="w-full" loading={busy}>{t("auth.reset_send")}</Button>
        </form>
      )}
      <Link to="/login" className="mt-4 block text-center text-sm text-accent hover:underline">{t("auth.login")}</Link>
    </AuthLayout>
  );
}
