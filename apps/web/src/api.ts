import { formatMoney as money, parseDecimal, parseMoney } from "./finance-utils.js";
export { money, parseDecimal, parseMoney };
type Theme = "light" | "dark";
type Section = "inicio" | "movimentacoes" | "planejar" | "cartoes" | "patrimonio" | "compras" | "investimentos" | "ia" | "perfil";

const API_URL = import.meta.env.VITE_API_URL ?? "";
const API = API_URL + "/api/v1";
export const navigation: { id: Section; label: string; icon: string }[] = [
  { id: "inicio", label: "Início", icon: "⌂" },
  { id: "movimentacoes", label: "Movimentações", icon: "↕" },
  { id: "planejar", label: "Planejar", icon: "▤" },
  { id: "cartoes", label: "Cartões", icon: "▣" },
  { id: "patrimonio", label: "Dívidas e metas", icon: "◈" },
  { id: "compras", label: "Compras e estoque", icon: "▦" },
  { id: "investimentos", label: "Investimentos", icon: "↗" },
  { id: "ia", label: "IA financeira", icon: "✧" },
  { id: "perfil", label: "Perfil", icon: "◎" },
];
export const dateLabel = (value: string) =>
  new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "short", year: "numeric" }).format(new Date(value));

export function readTheme(): Theme {
  try {
    const saved = localStorage.getItem("sfi-theme");
    if (saved === "light" || saved === "dark") return saved;
    return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  } catch {
    return "light";
  }
}

function browserTimezone() {
  try { return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC"; }
  catch { return "UTC"; }
}

// Kept as no-op compatibility shims while older UI call sites are migrated.
export function token(_key: string): null { return null; }
export function saveTokens(_data: unknown): void {}
export function clearTokens(): void {}

let csrfToken: string | null = null;
let refreshInFlight: Promise<boolean> | null = null;
let lastRefreshAt = 0;
let lastRefreshSucceeded = false;

async function ensureCsrf(): Promise<string> {
  if (csrfToken) return csrfToken;
  const response = await fetch(API + "/auth/session/csrf", { credentials: "include" });
  if (!response.ok) throw new Error("Não foi possível iniciar uma sessão segura.");
  const data = await response.json() as { csrf_token: string };
  csrfToken = data.csrf_token;
  return csrfToken;
}

async function refreshAccessToken(): Promise<boolean> {
  if (lastRefreshSucceeded && Date.now() - lastRefreshAt < 1500) return true;
  if (!refreshInFlight) {
    lastRefreshSucceeded = false;
    refreshInFlight = (async () => {
      const rotate = async (): Promise<boolean> => {
        try {
          // Another tab may have refreshed while this tab waited for the lock.
          const current = await fetch(API + "/auth/me", { credentials: "include" });
          if (current.ok) return true;
          const csrf = await ensureCsrf();
          let response = await fetch(API + "/auth/session/refresh", {
            method: "POST",
            credentials: "include",
            headers: { "X-CSRF-Token": csrf, "Content-Type": "application/json" },
          });
          if (response.status === 403) {
            csrfToken = null;
            const renewedCsrf = await ensureCsrf();
            response = await fetch(API + "/auth/session/refresh", {
              method: "POST",
              credentials: "include",
              headers: { "X-CSRF-Token": renewedCsrf, "Content-Type": "application/json" },
            });
          }
          return response.ok;
        } catch {
          return false;
        }
      };

      try {
        const lockManager =
          typeof navigator !== "undefined" ? navigator.locks : undefined;
        if (lockManager && typeof lockManager.request === "function") {
          try {
            return await lockManager.request("sfi-session-refresh", rotate);
          } catch {
            // If the browser exposes Web Locks but refuses the lock, do not
            // rotate without cross-tab coordination. Recheck the shared cookie
            // session once; otherwise let the user authenticate again.
            try {
              const current = await fetch(API + "/auth/me", { credentials: "include" });
              return current.ok;
            } catch {
              return false;
            }
          }
        }
        // Same-tab requests are still serialized by refreshInFlight.
        // Browsers without Web Locks cannot safely coordinate separate tabs.
        return await rotate();
      } finally {
        refreshInFlight = null;
      }
    })().then((succeeded) => {
      if (succeeded) {
        lastRefreshSucceeded = true;
        lastRefreshAt = Date.now();
      }
      return succeeded;
    });
  }
  return refreshInFlight;
}

export async function request<T>(path: string, options: RequestInit = {}, authenticated = true): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const unsafe = !["GET", "HEAD", "OPTIONS"].includes(method);
  const browserSessionRoute = path.startsWith("/auth/session/");
  const needsCsrf = unsafe && (authenticated || browserSessionRoute);

  const execute = async () => {
    const headers = new Headers(options.headers);
    if (!headers.has("Content-Type") && options.body !== undefined) headers.set("Content-Type", "application/json");
    headers.set("X-Timezone", browserTimezone());
    if (needsCsrf) {
      const csrf = await ensureCsrf();
      headers.set("X-CSRF-Token", csrf);
    }
    return fetch(API + path, { ...options, method, headers, credentials: "include" });
  };

  let response = await execute();
  if (response.status === 403 && needsCsrf) {
    csrfToken = null;
    response = await execute();
  }
  if (response.status === 401 && authenticated && path !== "/auth/session/refresh" && await refreshAccessToken()) {
    response = await execute();
  }
  if (!response.ok) {
    let message = "Não foi possível concluir. Tente novamente.";
    try {
      const body = await response.json();
      message = typeof body.detail === "string" ? body.detail : message;
    } catch {}
    throw new Error(message);
  }
  if (response.status === 204) return undefined as T;
  return await response.json() as T;
}
