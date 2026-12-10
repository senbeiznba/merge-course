"use server";

import { revalidatePath } from "next/cache";

import type { ActionResult } from "@/app/actions/result";
import { api, ApiUnavailableError, fieldErrors, problemMessage } from "@/lib/api";
import { actionSession } from "@/lib/dal";
import type { FormState, Lesson, Progress } from "@/lib/types";

export interface LessonFormState extends FormState {
  lessonId?: number;
}

function lessonFromForm(formData: FormData) {
  const minutes = Number(formData.get("minutes") ?? 0);
  const seconds = Number(formData.get("seconds") ?? 0);
  const positionRaw = String(formData.get("position") ?? "").trim();
  return {
    title: String(formData.get("title") ?? "").trim(),
    description: String(formData.get("description") ?? ""),
    durationSeconds: Math.round(minutes) * 60 + Math.round(seconds),
    position: positionRaw ? Number(positionRaw) : null,
    isPreview: formData.get("isPreview") === "on",
  };
}

function validateLesson(data: ReturnType<typeof lessonFromForm>): Record<string, string> {
  const errors: Record<string, string> = {};
  if (data.title.length < 3 || data.title.length > 120) errors.title = "Название - от 3 до 120 знаков";
  if (data.description.length > 2000) errors.description = "Описание - до 2000 знаков";
  if (!Number.isFinite(data.durationSeconds) || data.durationSeconds < 1 || data.durationSeconds > 21600)
    errors.durationSeconds = "Длительность - от 1 секунды до 6 часов";
  if (data.position !== null && (!Number.isInteger(data.position) || data.position < 1))
    errors.position = "Порядок - целое число от 1";
  return errors;
}

export async function saveLessonAction(
  courseId: string,
  lessonId: number | null,
  _prev: LessonFormState,
  formData: FormData,
): Promise<LessonFormState> {
  const session = await actionSession();
  if (!session) return { ok: false, message: "Сессия истекла, войдите снова" };
  if (session.user.role !== "admin") return { ok: false, message: "Недостаточно прав" };
  const data = lessonFromForm(formData);
  const errors = validateLesson(data);
  if (lessonId !== null && data.position === null) errors.position = "Укажите порядок";
  if (Object.keys(errors).length) return { ok: false, fieldErrors: errors };
  const body = lessonId === null && data.position === null ? { ...data, position: undefined } : data;
  try {
    const res =
      lessonId === null
        ? await api<Lesson>(`/courses/${encodeURIComponent(courseId)}/lessons`, { method: "POST", token: session.token, body })
        : await api<Lesson>(`/lessons/${lessonId}`, { method: "PUT", token: session.token, body });
    if (!res.ok) return { ok: false, message: problemMessage(res.problem), fieldErrors: fieldErrors(res.problem) };
    revalidatePath(`/admin/courses/${courseId}/lessons`);
    revalidatePath(`/courses/${courseId}`);
    return { ok: true, message: lessonId === null ? "Урок создан" : "Урок сохранён", lessonId: res.data.id };
  } catch (err) {
    if (err instanceof ApiUnavailableError) return { ok: false, message: err.message };
    throw err;
  }
}

export async function deleteLessonAction(courseId: string, lessonId: number): Promise<ActionResult> {
  const session = await actionSession();
  if (!session || session.user.role !== "admin") return { ok: false, message: "Недостаточно прав" };
  try {
    const res = await api(`/lessons/${lessonId}`, { method: "DELETE", token: session.token });
    if (!res.ok) return { ok: false, message: problemMessage(res.problem) };
  } catch (err) {
    if (err instanceof ApiUnavailableError) return { ok: false, message: err.message };
    throw err;
  }
  revalidatePath(`/admin/courses/${courseId}/lessons`);
  return { ok: true, data: undefined };
}

export async function setProgressAction(lessonId: number, completed: boolean): Promise<ActionResult<Progress>> {
  const session = await actionSession();
  if (!session) return { ok: false, message: "Нужно войти", needLogin: true };
  try {
    const res = await api<Progress>(`/lessons/${lessonId}/progress`, {
      method: "PUT",
      token: session.token,
      body: { completed },
    });
    if (!res.ok) return { ok: false, message: problemMessage(res.problem), status: res.status };
    revalidatePath("/my-courses");
    return { ok: true, data: res.data };
  } catch (err) {
    if (err instanceof ApiUnavailableError) return { ok: false, message: err.message };
    throw err;
  }
}

/** Фишка «Продолжить с того же места»: плеер сообщает позицию не чаще раза в 15 секунд и при паузе. */
export async function savePositionAction(lessonId: number, seconds: number): Promise<ActionResult> {
  const session = await actionSession();
  if (!session || session.user.role !== "student") return { ok: false, message: "Позиция не сохраняется" };
  try {
    const res = await api(`/lessons/${lessonId}/position`, {
      method: "PUT",
      token: session.token,
      body: { positionSeconds: Math.max(0, Math.floor(seconds)) },
    });
    if (!res.ok) return { ok: false, message: problemMessage(res.problem) };
    return { ok: true, data: undefined };
  } catch (err) {
    if (err instanceof ApiUnavailableError) return { ok: false, message: err.message };
    throw err;
  }
}
