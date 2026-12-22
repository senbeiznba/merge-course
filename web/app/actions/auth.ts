"use server";

import { redirect } from "next/navigation";

import { api, ApiUnavailableError, fieldErrors, problemMessage } from "@/lib/api";
import { safeNext } from "@/lib/format";
import { clearSession, setSession } from "@/lib/session";
import type { FormState } from "@/lib/types";

interface TokenOut {
  accessToken: string;
  expiresIn: number;
  role: string;
}

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

async function login(formData: FormData): Promise<FormState> {
  const email = String(formData.get("email") ?? "").trim();
  const password = String(formData.get("password") ?? "");
  const next = safeNext(formData.get("next"));
  const errors: Record<string, string> = {};
  if (!EMAIL_RE.test(email)) errors.email = "Введите e-mail";
  if (!password) errors.password = "Введите пароль";
  if (Object.keys(errors).length) return { ok: false, fieldErrors: errors };

  let res;
  try {
    res = await api<TokenOut>("/auth/login", { method: "POST", body: { email, password } });
  } catch (err) {
    if (err instanceof ApiUnavailableError) return { ok: false, message: err.message };
    throw err;
  }
  if (!res.ok) {
    if (res.status === 429) {
      const wait = Math.ceil(Number(res.headers.get("Retry-After") ?? "60") / 60);
      return { ok: false, message: `Слишком много неудачных попыток. Попробуйте через ${wait} мин.` };
    }
    if (res.status === 422) return { ok: false, fieldErrors: fieldErrors(res.problem) };
    return { ok: false, message: "Неверный e-mail или пароль" };
  }
  await setSession(res.data.accessToken, res.data.expiresIn);
  redirect(next);
}

async function register(formData: FormData): Promise<FormState> {
  const name = String(formData.get("name") ?? "").trim();
  const email = String(formData.get("email") ?? "").trim();
  const password = String(formData.get("password") ?? "");
  const next = safeNext(formData.get("next"));
  const errors: Record<string, string> = {};
  if (name.length < 2) errors.name = "Имя - не короче 2 знаков";
  if (!EMAIL_RE.test(email)) errors.email = "Введите корректный e-mail";
  if (password.length < 15 || password.length > 128) errors.password = "Пароль - от 15 до 128 знаков";
  if (Object.keys(errors).length) return { ok: false, fieldErrors: errors };

  let res;
  try {
    res = await api<TokenOut>("/auth/register", { method: "POST", body: { name, email, password } });
  } catch (err) {
    if (err instanceof ApiUnavailableError) return { ok: false, message: err.message };
    throw err;
  }
  if (!res.ok) {
    if (res.status === 409) return { ok: false, fieldErrors: { email: "Этот e-mail уже зарегистрирован" } };
    if (res.status === 422) return { ok: false, fieldErrors: fieldErrors(res.problem) };
    return { ok: false, message: problemMessage(res.problem) };
  }
  await setSession(res.data.accessToken, res.data.expiresIn);
  redirect(next);
}

/** Вернуть в форму введённые значения (кроме пароля), если действие не удалось. */
function keepValues(result: FormState, formData: FormData, names: string[]): FormState {
  if (result.ok) return result;
  const values: Record<string, string> = {};
  for (const name of names) values[name] = String(formData.get(name) ?? "");
  return { ...result, values };
}

export async function loginAction(_prev: FormState, formData: FormData): Promise<FormState> {
  return keepValues(await login(formData), formData, ["email"]);
}

export async function registerAction(_prev: FormState, formData: FormData): Promise<FormState> {
  return keepValues(await register(formData), formData, ["name", "email"]);
}

export async function logoutAction(): Promise<void> {
  await clearSession();
  redirect("/");
}
