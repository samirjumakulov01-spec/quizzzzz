import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { onAuthLost, tokenStore } from "../services/api";
import { authApi } from "../services/endpoints";
import type { Role, User } from "../types";
import { usePreferences } from "./PreferencesContext";

interface AuthValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (data: Parameters<typeof authApi.register>[0]) => Promise<User>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  setUser: (u: User) => void;
  /** UI-only convenience. The backend re-checks every permission. */
  hasRole: (...roles: Role[]) => boolean;
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const { hydrate, registerPersist, language } = usePreferences();

  const adopt = useCallback(
    (u: User) => {
      setUser(u);
      hydrate(u.preferences);
    },
    [hydrate],
  );

  useEffect(() => {
    let cancelled = false;
    if (!tokenStore.access && !tokenStore.refresh) {
      setLoading(false);
      return;
    }
    authApi
      .me()
      .then((u) => !cancelled && adopt(u))
      .catch(() => tokenStore.clear())
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [adopt]);

  useEffect(() => onAuthLost(() => setUser(null)), []);

  // Persist language/theme changes to the database while logged in.
  useEffect(() => {
    if (!user) {
      registerPersist(null);
      return;
    }
    registerPersist((p) => {
      authApi.updatePreferences(p).catch(() => undefined);
    });
    return () => registerPersist(null);
  }, [user, registerPersist]);

  const login = useCallback(
    async (email: string, password: string) => {
      const data = await authApi.login(email, password);
      tokenStore.set(data.access, data.refresh);
      adopt(data.user);
      return data.user;
    },
    [adopt],
  );

  const register = useCallback(
    async (payload: Parameters<typeof authApi.register>[0]) => {
      const data = await authApi.register({ ...payload, language: payload.language ?? language });
      tokenStore.set(data.access, data.refresh);
      adopt(data.user);
      return data.user;
    },
    [adopt, language],
  );

  const logout = useCallback(async () => {
    const refresh = tokenStore.refresh;
    try {
      if (refresh) await authApi.logout(refresh);
    } catch {
      /* token may already be invalid */
    }
    tokenStore.clear();
    setUser(null);
  }, []);

  const refreshUser = useCallback(async () => {
    adopt(await authApi.me());
  }, [adopt]);

  const value = useMemo<AuthValue>(
    () => ({
      user,
      loading,
      login,
      register,
      logout,
      refreshUser,
      setUser: adopt,
      hasRole: (...roles) => !!user && (roles.includes(user.role) || (user.role === "admin" && roles.includes("creator"))),
    }),
    [user, loading, login, register, logout, refreshUser, adopt],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
