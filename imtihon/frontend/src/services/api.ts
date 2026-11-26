import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";

/** Base URL: same-origin "/api" in dev (Vite proxy) or VITE_API_URL in production. */
export const API_BASE = (import.meta.env.VITE_API_URL as string | undefined) || "/api";

const ACCESS_KEY = "imtihon.access";
const REFRESH_KEY = "imtihon.refresh";

export const tokenStore = {
  get access() {
    return localStorage.getItem(ACCESS_KEY);
  },
  get refresh() {
    return localStorage.getItem(REFRESH_KEY);
  },
  set(access: string, refresh?: string) {
    localStorage.setItem(ACCESS_KEY, access);
    if (refresh) localStorage.setItem(REFRESH_KEY, refresh);
  },
  clear() {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
  },
};

export const api = axios.create({ baseURL: API_BASE, timeout: 60_000 });

let currentLanguage = "uz";
export function setApiLanguage(lang: string) {
  currentLanguage = lang;
}

api.interceptors.request.use((config) => {
  const token = tokenStore.access;
  if (token) config.headers.Authorization = `Bearer ${token}`;
  config.headers["Accept-Language"] = currentLanguage;
  return config;
});

// ---- transparent access-token refresh (single flight) ----
let refreshing: Promise<string | null> | null = null;
const authListeners = new Set<() => void>();
export function onAuthLost(fn: () => void) {
  authListeners.add(fn);
  return () => authListeners.delete(fn);
}

async function refreshAccess(): Promise<string | null> {
  const refresh = tokenStore.refresh;
  if (!refresh) return null;
  try {
    const { data } = await axios.post(`${API_BASE}/auth/refresh/`, { refresh });
    tokenStore.set(data.access, data.refresh);
    return data.access as string;
  } catch {
    tokenStore.clear();
    authListeners.forEach((fn) => fn());
    return null;
  }
}

api.interceptors.response.use(
  (r) => r,
  async (error: AxiosError) => {
    const original = error.config as (InternalAxiosRequestConfig & { _retry?: boolean }) | undefined;
    const url = original?.url ?? "";
    if (error.response?.status === 401 && original && !original._retry && !url.includes("/auth/")) {
      original._retry = true;
      refreshing ??= refreshAccess().finally(() => {
        refreshing = null;
      });
      const token = await refreshing;
      if (token) {
        original.headers.Authorization = `Bearer ${token}`;
        return api(original);
      }
    }
    return Promise.reject(error);
  },
);

/** Turn any API error into a readable message (DRF field errors included). */
export function errorMessage(err: unknown, fallback = "Something went wrong"): string {
  if (axios.isAxiosError(err)) {
    if (!err.response) return err.code === "ECONNABORTED" ? "Request timed out" : "Network error - is the server running?";
    const data = err.response.data as unknown;
    if (typeof data === "string") return data.slice(0, 300) || fallback;
    if (data && typeof data === "object") {
      const d = data as Record<string, unknown>;
      if (typeof d.detail === "string") return d.detail;
      const parts: string[] = [];
      for (const [key, value] of Object.entries(d)) {
        const msg = Array.isArray(value) ? value.join(" ") : typeof value === "string" ? value : JSON.stringify(value);
        parts.push(key === "non_field_errors" ? msg : `${key}: ${msg}`);
      }
      if (parts.length) return parts.join(" · ");
    }
    return `${fallback} (${err.response.status})`;
  }
  return err instanceof Error ? err.message : fallback;
}

/** Download an authenticated file response (export endpoints). */
export async function downloadFile(url: string, fallbackName: string) {
  const resp = await api.get(url, { responseType: "blob" });
  const disposition = String(resp.headers["content-disposition"] ?? "");
  const match = /filename="?([^"]+)"?/.exec(disposition);
  const href = URL.createObjectURL(resp.data as Blob);
  const a = document.createElement("a");
  a.href = href;
  a.download = match?.[1] ?? fallbackName;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(href);
}

export function wsUrl(path: string) {
  const explicit = import.meta.env.VITE_WS_URL as string | undefined;
  const base = explicit || `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}`;
  return `${base}${path}?token=${encodeURIComponent(tokenStore.access ?? "")}`;
}
