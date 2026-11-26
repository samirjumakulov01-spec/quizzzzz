import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Button, cx, Input } from "../../components/ui";
import { useAuth } from "../../contexts/AuthContext";
import { useT } from "../../contexts/PreferencesContext";
import AuthLayout from "../../layouts/AuthLayout";
import { errorMessage } from "../../services/api";

export default function Register() {
  const t = useT();
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ email: "", username: "", full_name: "", password: "", role: "student" as "student" | "creator" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await register(form);
      navigate("/dashboard", { replace: true });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthLayout title={t("auth.register")}>
      <form onSubmit={submit} className="space-y-4">
        <div>
          <span className="mb-1.5 block text-sm font-medium text-text">{t("auth.role")}</span>
          <div className="grid grid-cols-2 gap-2">
            {(["student", "creator"] as const).map((role) => (
              <button
                type="button"
                key={role}
                onClick={() => setForm((f) => ({ ...f, role }))}
                className={cx(
                  "rounded-xl border px-3 py-3 text-sm font-medium transition",
                  form.role === role ? "border-accent bg-accent-soft text-accent" : "border-border bg-surface-2 text-muted hover:text-text",
                )}
              >
                {t(role === "student" ? "auth.role_student" : "auth.role_creator")}
              </button>
            ))}
          </div>
        </div>
        <Input label={t("auth.full_name")} value={form.full_name} onChange={set("full_name")} autoComplete="name" />
        <Input label={t("auth.username")} required value={form.username} onChange={set("username")} autoComplete="username" />
        <Input label={t("auth.email")} type="email" required value={form.email} onChange={set("email")} autoComplete="email" />
        <Input label={t("auth.password")} type="password" required minLength={8} value={form.password} onChange={set("password")}
          autoComplete="new-password" hint={t("auth.password_hint")} />
        {error && <p role="alert" className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger">{error}</p>}
        <Button type="submit" className="w-full" loading={busy}>{t("auth.register")}</Button>
        <p className="text-center text-sm text-muted">
          {t("auth.have_account")} <Link to="/login" className="text-accent hover:underline">{t("auth.login")}</Link>
        </p>
      </form>
    </AuthLayout>
  );
}
