import "server-only";

import { API_URL } from "@/lib/config";
import type { FieldError, Problem } from "@/lib/types";

/** API не ответил (остановлен, сеть). Страницы показывают понятное сообщение (UI-01). */
export class ApiUnavailableError extends Error {
  constructor() {
    super("Сервис временно недоступен. Попробуйте обновить страницу чуть позже.");
    this.name = "ApiUnavailableError";
  }
}

export type ApiResult<T> =
  | { ok: true; status: number; data: T; headers: Headers }
  | { ok: false; status: number; problem: Problem; headers: Headers };

interface ApiOptions {
  method?: string;
  token?: string;
  body?: unknown;
  query?: Record<string, string | number | boolean | undefined | null>;
}

/** Запрос к FastAPI с сервера Next.js. JWT передаётся в Authorization: Bearer и в браузер не попадает. */
export async function api<T>(path: string, options: ApiOptions = {}): Promise<ApiResult<T>> {
  const url = new URL(API_URL + path);
  for (const [key, value] of Object.entries(options.query ?? {})) {
    if (value !== undefined && value !== null && value !== "") url.searchParams.set(key, String(value));
  }
  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.token) headers.Authorization = `Bearer ${options.token}`;
  if (options.body !== undefined) headers["Content-Type"] = "application/json";

  let res: Response;
  try {
    res = await fetch(url, {
      method: options.method ?? "GET",
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      cache: "no-store",
      signal: AbortSignal.timeout(25_000),
    });
  } catch {
    throw new ApiUnavailableError();
  }

  if (res.ok) {
    const data = res.status === 204 ? (undefined as T) : ((await res.json()) as T);
    return { ok: true, status: res.status, data, headers: res.headers };
  }
  let problem: Problem;
  try {
    problem = (await res.json()) as Problem;
  } catch {
    problem = { type: "about:blank", title: res.statusText, status: res.status };
  }
  if (res.status >= 500 && res.status !== 502 && !problem.type?.includes("ai-")) {
    throw new ApiUnavailableError();
  }
  return { ok: false, status: res.status, problem, headers: res.headers };
}

/** Ошибки Problem Details (errors) -> сообщения у полей формы (UI-02). */
export function fieldErrors(problem: Problem): Record<string, string> {
  const result: Record<string, string> = {};
  for (const e of problem.errors ?? ([] as FieldError[])) {
    const field = e.field.split(".").pop() ?? e.field;
    if (!result[field]) result[field] = e.message;
  }
  return result;
}

export function problemMessage(problem: Problem, fallback = "Не удалось выполнить действие"): string {
  return problem.detail || problem.title || fallback;
}

/** GraphQL-запрос с сервера (для «Мои курсы»). */
export async function graphql<T>(query: string, token: string, variables: Record<string, unknown> = {}) {
  const res = await api<{ data?: T; errors?: { message: string }[] }>("/graphql", {
    method: "POST",
    token,
    body: { query, variables },
  });
  if (!res.ok) return { data: undefined, errors: [{ message: problemMessage(res.problem) }], status: res.status };
  return { data: res.data.data, errors: res.data.errors, status: res.status };
}
