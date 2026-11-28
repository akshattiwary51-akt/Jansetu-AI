import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";
import { useSession } from "../store/session";
import type { Answers, FormField, User } from "./types";

export const api = axios.create({ baseURL: "/api/v1", timeout: 15000 });

function csrfHeader() {
  const match = document.cookie.match(/(?:^|; )csrf_refresh_token=([^;]+)/);
  return match ? { "X-CSRF-TOKEN": decodeURIComponent(match[1]) } : null;
}

let pending: Promise<boolean> | null = null;

async function doRefresh(): Promise<boolean> {
  const headers = csrfHeader(); // read inside the lock: another tab may have rotated it
  if (!headers) {
    useSession.getState().clear();
    return false;
  }
  try {
    const { data } = await axios.post<{ access_token: string; user: User }>(
      "/api/v1/auth/refresh", null, { headers });
    useSession.getState().signIn(data.access_token, data.user);
    return true;
  } catch {
    useSession.getState().clear();
    return false;
  }
}

/** One refresh at a time, within this tab and (where supported) across tabs. */
export function refreshSession(): Promise<boolean> {
  pending ??= (
    navigator.locks ? navigator.locks.request("jansetu-refresh", doRefresh) : doRefresh()
  ).finally(() => {
    pending = null;
  }) as Promise<boolean>;
  return pending;
}

api.interceptors.request.use((config) => {
  const token = useSession.getState().token;
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

api.interceptors.response.use(undefined, async (error: AxiosError) => {
  const config = error.config as (InternalAxiosRequestConfig & { retried?: boolean }) | undefined;
  if (error.response?.status === 401 && config && !config.retried &&
      !config.url?.startsWith("/auth/")) {
    config.retried = true;
    if (await refreshSession()) return api(config);
  }
  throw error;
});

export async function signOut() {
  const send = () => axios.post("/api/v1/auth/logout", null, { headers: csrfHeader() ?? {} });
  try {
    await send();
  } catch (error) {
    // Only treat the session as ended if the server says it already is.
    if ((error as AxiosError).response?.status !== 401) throw error;
  }
  useSession.getState().clear();
}

/** Turn form strings into the typed values the API expects. Blank answers are left out. */
export function toAnswers(fields: FormField[], values: Record<string, string>): Answers {
  const answers: Answers = {};
  for (const field of fields) {
    const raw = (values[field.name] ?? "").trim();
    if (raw === "") continue;
    if (field.type === "boolean") answers[field.name] = raw === "true";
    else if (field.type === "number") answers[field.name] = Number(raw);
    else answers[field.name] = raw;
  }
  return answers;
}

interface ApiErrorBody {
  error?: { message?: string; fields?: Record<string, string> };
}

export function errorMessage(error: unknown): string {
  const body = (error as AxiosError<ApiErrorBody>)?.response?.data?.error;
  if (!body) return "Could not reach the server. Check your connection and try again.";
  const fields = Object.entries(body.fields ?? {}).map(([k, v]) => `${k}: ${v}`);
  return [body.message, ...fields].filter(Boolean).join(" ");
}
