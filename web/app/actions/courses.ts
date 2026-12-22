"use server";

import { revalidatePath } from "next/cache";

import type { ActionResult } from "@/app/actions/result";
import { api, ApiUnavailableError, fieldErrors, problemMessage } from "@/lib/api";
import { actionSession } from "@/lib/dal";
import type { Course, FormState } from "@/lib/types";

const NEED_LOGIN = { ok: false as const, message: "Нужно войти", needLogin: true };

async function guarded<T>(fn: () => Promise<ActionResult<T>>): Promise<ActionResult<T>> {
  try {
    return await fn();
  } catch (err) {
    if (err instanceof ApiUnavailableError) return { ok: false, message: err.message };
    throw err;
  }
}

export async function likeAction(courseId: string): Promise<ActionResult<{ likes: number }>> {
  const session = await actionSession();
  if (!session) return NEED_LOGIN;
  return guarded(async () => {
    const res = await api<Course>(`/courses/${encodeURIComponent(courseId)}/like`, { method: "POST", token: session.token });
    if (!res.ok) return { ok: false, message: problemMessage(res.problem), status: res.status };
    return { ok: true, data: { likes: res.data.likes } };
  });
}

export async function enrollAction(courseId: string): Promise<ActionResult<{ enrollmentId: number }>> {
  const session = await actionSession();
  if (!session) return NEED_LOGIN;
  return guarded(async () => {
    const res = await api<{ id: number }>("/enrollments", { method: "POST", token: session.token, body: { courseId } });
    if (!res.ok) {
      const message = res.status === 409 ? "Вы уже записаны на этот курс" : problemMessage(res.problem);
      return { ok: false, message, status: res.status };
    }
    revalidatePath("/my-courses");
    return { ok: true, data: { enrollmentId: res.data.id } };
  });
}

export async function unenrollAction(enrollmentId: number): Promise<ActionResult> {
  const session = await actionSession();
  if (!session) return NEED_LOGIN;
  return guarded(async () => {
    const res = await api(`/enrollments/${enrollmentId}`, { method: "DELETE", token: session.token });
    if (!res.ok) return { ok: false, message: problemMessage(res.problem), status: res.status };
    revalidatePath("/my-courses");
    return { ok: true, data: undefined };
  });
}

export async function favoriteAction(courseId: string, favorite: boolean): Promise<ActionResult> {
  const session = await actionSession();
  if (!session) return NEED_LOGIN;
  return guarded(async () => {
    const res = await api(`/favorites/${encodeURIComponent(courseId)}`, {
      method: favorite ? "PUT" : "DELETE",
      token: session.token,
    });
    if (!res.ok) return { ok: false, message: problemMessage(res.problem), status: res.status };
    revalidatePath("/favorites");
    return { ok: true, data: undefined };
  });
}

// ---------- админка курсов (FR-07) ----------

function courseFromForm(formData: FormData) {
  return {
    title: String(formData.get("title") ?? "").trim(),
    description: String(formData.get("description") ?? ""),
    credits: Number(formData.get("credits") ?? 0),
    level: String(formData.get("level") ?? "beginner"),
    isElective: formData.get("isElective") === "on",
  };
}

function validateCourse(data: ReturnType<typeof courseFromForm>, id?: string): Record<string, string> {
  const errors: Record<string, string> = {};
  if (id !== undefined && !/^[a-z0-9]+(-[a-z0-9]+)*$/.test(id)) errors.id = "Только a-z, 0-9 и дефисы между ними";
  if (id !== undefined && id.length > 64) errors.id = "Не длиннее 64 знаков";
  if (data.title.length < 3 || data.title.length > 120) errors.title = "Название - от 3 до 120 знаков";
  if (data.description.length > 2000) errors.description = "Описание - до 2000 знаков";
  if (!Number.isInteger(data.credits) || data.credits <= 0) errors.credits = "Кредиты - целое число больше 0";
  if (!["beginner", "intermediate", "advanced"].includes(data.level)) errors.level = "Выберите уровень";
  return errors;
}

async function adminSession() {
  const session = await actionSession();
  if (!session) return { error: { ok: false, message: "Сессия истекла, войдите снова" } as FormState };
  if (session.user.role !== "admin") return { error: { ok: false, message: "Недостаточно прав" } as FormState };
  return { session };
}

async function createCourse(formData: FormData): Promise<FormState> {
  const { session, error } = await adminSession();
  if (!session) return error;
  const id = String(formData.get("id") ?? "").trim();
  const data = courseFromForm(formData);
  const errors = validateCourse(data, id);
  if (Object.keys(errors).length) return { ok: false, fieldErrors: errors };
  try {
    const res = await api<Course>("/courses", { method: "POST", token: session.token, body: { id, ...data } });
    if (!res.ok) {
      if (res.status === 409) return { ok: false, fieldErrors: { id: "Курс с таким id уже есть" } };
      return { ok: false, message: problemMessage(res.problem), fieldErrors: fieldErrors(res.problem) };
    }
  } catch (err) {
    if (err instanceof ApiUnavailableError) return { ok: false, message: err.message };
    throw err;
  }
  revalidatePath("/admin/courses");
  revalidatePath("/courses");
  return { ok: true, message: "Курс создан" };
}

async function updateCourse(courseId: string, formData: FormData): Promise<FormState> {
  const { session, error } = await adminSession();
  if (!session) return error;
  const data = courseFromForm(formData);
  const errors = validateCourse(data);
  if (Object.keys(errors).length) return { ok: false, fieldErrors: errors };
  try {
    const res = await api<Course>(`/courses/${encodeURIComponent(courseId)}`, { method: "PUT", token: session.token, body: data });
    if (!res.ok) return { ok: false, message: problemMessage(res.problem), fieldErrors: fieldErrors(res.problem) };
  } catch (err) {
    if (err instanceof ApiUnavailableError) return { ok: false, message: err.message };
    throw err;
  }
  revalidatePath("/admin/courses");
  revalidatePath(`/courses/${courseId}`);
  return { ok: true, message: "Изменения сохранены" };
}

/** Вернуть в форму введённые значения (кроме пароля), если действие не удалось. */
function keepValues(result: FormState, formData: FormData, names: string[]): FormState {
  if (result.ok) return result;
  const values: Record<string, string> = {};
  for (const name of names) values[name] = String(formData.get(name) ?? "");
  return { ...result, values };
}

export async function createCourseAction(_prev: FormState, formData: FormData): Promise<FormState> {
  return keepValues(await createCourse(formData), formData, ["id", "title", "description", "credits", "level", "isElective"]);
}

export async function updateCourseAction(courseId: string, _prev: FormState, formData: FormData): Promise<FormState> {
  return keepValues(await updateCourse(courseId, formData), formData, ["id", "title", "description", "credits", "level", "isElective"]);
}

export async function deleteCourseAction(courseId: string): Promise<ActionResult> {
  const { session, error } = await adminSession();
  if (!session) return { ok: false, message: error.message ?? "Недостаточно прав" };
  return guarded(async () => {
    const res = await api(`/courses/${encodeURIComponent(courseId)}`, { method: "DELETE", token: session.token });
    if (!res.ok) {
      const message = res.status === 409 ? "На курс есть записи - удалить нельзя" : problemMessage(res.problem);
      return { ok: false, message, status: res.status };
    }
    revalidatePath("/admin/courses");
    revalidatePath("/courses");
    return { ok: true, data: undefined };
  });
}
