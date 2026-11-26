import type { ReactNode } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import { useT } from "../contexts/PreferencesContext";
import type { Role } from "../types";
import { Loading } from "./ui";

/** Route guard. This is a UX convenience only - the Django API enforces every permission. */
export function RequireAuth({ roles, children }: { roles?: Role[]; children: ReactNode }) {
  const { user, loading, hasRole } = useAuth();
  const location = useLocation();
  const t = useT();
  if (loading) return <Loading />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  if (roles && !hasRole(...roles)) {
    return (
      <div className="py-20 text-center">
        <p className="text-lg font-semibold text-text">{t("error.forbidden")}</p>
        <Link to="/dashboard" className="mt-4 inline-block text-accent hover:underline">
          {t("error.go_home")}
        </Link>
      </div>
    );
  }
  return <>{children}</>;
}

export function GuestOnly({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) return <Loading />;
  if (user) return <Navigate to="/dashboard" replace />;
  return <>{children}</>;
}
