import "server-only";

import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { cache } from "react";

import { api, ApiUnavailableError } from "@/lib/api";
import { getToken } from "@/lib/session";
import type { Me } from "@/lib/types";

/**
 * Слой доступа к данным (DAL). Роль и сессия проверяются здесь - на самой странице и в
 * каждом Server Action. proxy.ts только делает ранний редирект и защитой не считается.
 */
export interface Session {
  user: Me;
  token: string;
}

interface SessionState {
  session: Session | null;
  expired: boolean;
}

export const getSession = cache(async (): Promise<SessionState> => {
  const token = await getToken();
  if (!token) return { session: null, expired: false };
  try {
    const res = await api<Me>("/me", { token });
    if (res.ok) return { session: { user: res.data, token }, expired: false };
    return { session: null, expired: res.status === 401 };
  } catch (err) {
    if (err instanceof ApiUnavailableError) return { session: null, expired: false };
    throw err;
  }
});

async function currentPath(): Promise<string> {
  return (await headers()).get("x-pathname") ?? "/";
}

export async function loginUrl(expired: boolean): Promise<string> {
  const next = encodeURIComponent(await currentPath());
  return `/login?next=${next}${expired ? "&expired=1" : ""}`;
}

/** Нужен вход: гость - на /login?next=..., истёкшая сессия - с сообщением «Сессия истекла». */
export async function verifySession(): Promise<Session> {
  const { session, expired } = await getSession();
  if (!session) redirect(await loginUrl(expired));
  return session;
}

/** Только admin. Студент получает null - страница показывает «Недостаточно прав». */
export async function verifyAdmin(): Promise<Session | null> {
  const session = await verifySession();
  return session.user.role === "admin" ? session : null;
}

/** Для Server Actions: сессия или null (действие само вернёт понятную ошибку или редирект). */
export async function actionSession(): Promise<Session | null> {
  return (await getSession()).session;
}
