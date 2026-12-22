"use server";

import type { ActionResult } from "@/app/actions/result";
import { api, ApiUnavailableError, problemMessage } from "@/lib/api";
import { actionSession } from "@/lib/dal";

export interface Recommendation {
  courseId: string;
  title: string;
  reason: string;
}
export interface Source {
  courseId: string;
  title: string;
  score: number;
}

async function call<T>(path: string, init: { method: string; body?: unknown; query?: Record<string, string | number> }): Promise<ActionResult<T>> {
  const session = await actionSession();
  if (!session) return { ok: false, message: "Сессия истекла, войдите снова", needLogin: true };
  try {
    const res = await api<T>(path, { ...init, token: session.token });
    if (!res.ok) {
      if (res.status === 429) return { ok: false, message: "Слишком много запросов к AI. Подождите минуту.", status: 429 };
      if (res.status === 503) return { ok: false, message: "AI сейчас недоступен. Остальное приложение работает.", status: 503 };
      if (res.status === 502) return { ok: false, message: "AI вернул некорректный ответ. Попробуйте переформулировать.", status: 502 };
      const field = res.problem.errors?.[0]?.message;
      return { ok: false, message: field ? `Проверьте ввод: ${field}` : problemMessage(res.problem), status: res.status };
    }
    return { ok: true, data: res.data };
  } catch (err) {
    if (err instanceof ApiUnavailableError) return { ok: false, message: err.message };
    throw err;
  }
}

export async function recommendAction(interests: string) {
  return call<{ recommendations: Recommendation[]; mode: string; model: string }>("/ai/recommend", {
    method: "POST",
    body: { interests },
  });
}

export async function askAction(question: string) {
  return call<{ answer: string; sources: Source[]; mode: string }>("/ai/ask", { method: "POST", body: { question } });
}

export async function searchAction(q: string) {
  return call<Source[]>("/search", { method: "GET", query: { q, limit: 5 } });
}
