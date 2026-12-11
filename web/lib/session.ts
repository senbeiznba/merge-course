import "server-only";

import { cookies } from "next/headers";

import { COOKIE_SECURE, SESSION_COOKIE } from "@/lib/config";

/** Cookie session: httpOnly, Secure, SameSite=Lax (SEC-07). Внутри - JWT, JavaScript его не видит. */
export async function getToken(): Promise<string | undefined> {
  return (await cookies()).get(SESSION_COOKIE)?.value || undefined;
}

export async function setSession(token: string, maxAgeSeconds: number): Promise<void> {
  (await cookies()).set(SESSION_COOKIE, token, {
    httpOnly: true,
    secure: COOKIE_SECURE,
    sameSite: "lax",
    path: "/",
    maxAge: maxAgeSeconds,
  });
}

export async function clearSession(): Promise<void> {
  (await cookies()).delete(SESSION_COOKIE);
}
