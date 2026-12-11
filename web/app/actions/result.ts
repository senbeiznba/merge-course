/** Результат «кнопочных» Server Actions: успех с данными или понятная ошибка. */
export type ActionResult<T = undefined> =
  | { ok: true; data: T }
  | { ok: false; message: string; needLogin?: boolean; status?: number };
