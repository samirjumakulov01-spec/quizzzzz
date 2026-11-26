import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Button, Input } from "../../components/ui";
import { useAuth } from "../../contexts/AuthContext";
import { useT } from "../../contexts/PreferencesContext";
import AuthLayout from "../../layouts/AuthLayout";
import { errorMessage } from "../../services/api";

export default function Login() {
  const t = useT();
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email, password);
      const from = (location.state as { from?: string } | null)?.from;
      navigate(from && from !== "/login" ? from : "/dashboard", { replace: true });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthLayout title={t("auth.welcome")}>
      <form onSubmit={submit} className="space-y-4">
        <Input label={t("auth.email")} type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        <Input label={t("auth.password")} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        {error && <p role="alert" className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger">{error}</p>}
        <Button type="submit" className="w-full" loading={busy}>{t("auth.login")}</Button>
        <div className="flex justify-between text-sm">
          <Link to="/forgot-password" className="text-accent hover:underline">{t("auth.forgot")}</Link>
          <span className="text-muted">
            {t("auth.no_account")} <Link to="/register" className="text-accent hover:underline">{t("auth.register")}</Link>
          </span>
        </div>
      </form>
    </AuthLayout>
  );
}
