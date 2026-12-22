"use client";

import { useRouter } from "next/navigation";
import { useRef, useState, useTransition } from "react";

import { deleteLessonAction, saveLessonAction, type LessonFormState } from "@/app/actions/lessons";
import { Alert, FieldMessage } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { formatBytes, formatDuration } from "@/lib/format";
import type { LessonAdmin } from "@/lib/types";

const ACCEPT = "video/mp4,video/webm,.mp4,.webm";

interface UploadResult {
  ok: boolean;
  message: string;
}

/** Загрузка файла: браузер -> Route Handler Next.js (поток) -> API. JWT в браузер не попадает. */
function uploadVideo(lessonId: number, file: File, onProgress: (pct: number) => void): Promise<UploadResult> {
  return new Promise((resolve) => {
    const xhr = new XMLHttpRequest();
    xhr.open("PUT", `/api/lessons/${lessonId}/video`);
    xhr.setRequestHeader("Content-Type", file.type || "application/octet-stream");
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(Math.round((100 * e.loaded) / e.total));
    xhr.onload = () => {
      if (xhr.status === 200) return resolve({ ok: true, message: "Видео загружено" });
      let detail = "";
      try {
        detail = (JSON.parse(xhr.responseText) as { detail?: string }).detail ?? "";
      } catch {
        /* не JSON */
      }
      const messages: Record<number, string> = {
        401: "Сессия истекла - войдите снова",
        403: "Недостаточно прав",
        404: "Урок не найден",
        413: detail || "Файл слишком большой",
        415: "Формат не поддерживается: нужен MP4 или WebM",
      };
      resolve({ ok: false, message: messages[xhr.status] ?? (detail || `Ошибка загрузки (${xhr.status})`) });
    };
    xhr.onerror = () => resolve({ ok: false, message: "Соединение прервалось. Урок остался черновиком - загрузите видео ещё раз." });
    xhr.send(file);
  });
}

function checkFile(file: File, maxMb: number): string | null {
  if (!/\.(mp4|webm)$/i.test(file.name) && !["video/mp4", "video/webm"].includes(file.type)) return "Выберите файл MP4 или WebM";
  if (file.size > maxMb * 1024 * 1024) return `Файл больше ${maxMb} МБ`;
  if (file.size === 0) return "Файл пустой";
  return null;
}

function LessonForm({
  courseId,
  lesson,
  maxMb,
  onDone,
}: {
  courseId: string;
  lesson?: LessonAdmin;
  maxMb: number;
  onDone: () => void;
}) {
  const [state, setState] = useState<LessonFormState>({ ok: false });
  const [fileError, setFileError] = useState<string | undefined>();
  const [progress, setProgress] = useState<number | null>(null);
  const [pending, start] = useTransition();
  const fileRef = useRef<HTMLInputElement>(null);
  const router = useRouter();
  const prefix = lesson ? `lesson-${lesson.id}` : "lesson-new";
  const err = state.fieldErrors ?? {};
  const busy = pending || progress !== null;

  function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const formData = new FormData(e.currentTarget);
    const file = fileRef.current?.files?.[0];
    const problem = file ? checkFile(file, maxMb) : null;
    if (problem) return setFileError(problem);
    setFileError(undefined);
    start(async () => {
      const res = await saveLessonAction(courseId, lesson?.id ?? null, { ok: false }, formData);
      setState(res);
      if (!res.ok || !res.lessonId) return;
      if (file) {
        // видео - вторым запросом: при отказе урок остаётся черновиком с кнопкой «Загрузить видео»
        setProgress(0);
        const up = await uploadVideo(res.lessonId, file, setProgress);
        setProgress(null);
        if (!up.ok) {
          setFileError(up.message);
          router.refresh();
          return;
        }
      }
      router.refresh();
      onDone();
    });
  }

  const describedBy = (name: string) => (err[name] ? `${prefix}-${name}-error` : undefined);
  const minutes = lesson ? Math.floor(lesson.durationSeconds / 60) : 5;
  const seconds = lesson ? lesson.durationSeconds % 60 : 0;

  return (
    <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2" noValidate>
      <div className="space-y-1.5 sm:col-span-2">
        <Label htmlFor={`${prefix}-title`}>Название</Label>
        <Input id={`${prefix}-title`} name="title" required minLength={3} maxLength={120} defaultValue={lesson?.title} aria-invalid={err.title ? true : undefined} aria-describedby={describedBy("title")} />
        <FieldMessage id={`${prefix}-title-error`} message={err.title} />
      </div>
      <div className="space-y-1.5 sm:col-span-2">
        <Label htmlFor={`${prefix}-description`}>Описание</Label>
        <Textarea id={`${prefix}-description`} name="description" maxLength={2000} defaultValue={lesson?.description} aria-invalid={err.description ? true : undefined} aria-describedby={describedBy("description")} />
        <FieldMessage id={`${prefix}-description-error`} message={err.description} />
      </div>
      <fieldset className="space-y-1.5">
        <legend className="text-sm font-medium">Длительность</legend>
        <div className="flex items-center gap-2">
          <Label htmlFor={`${prefix}-min`} className="sr-only">Минуты</Label>
          <Input id={`${prefix}-min`} name="minutes" type="number" min={0} max={360} defaultValue={minutes} className="w-24" aria-describedby={describedBy("durationSeconds")} />
          <span aria-hidden="true">мин</span>
          <Label htmlFor={`${prefix}-sec`} className="sr-only">Секунды</Label>
          <Input id={`${prefix}-sec`} name="seconds" type="number" min={0} max={59} defaultValue={seconds} className="w-24" aria-describedby={describedBy("durationSeconds")} />
          <span aria-hidden="true">с</span>
        </div>
        <FieldMessage id={`${prefix}-durationSeconds-error`} message={err.durationSeconds} />
      </fieldset>
      <div className="space-y-1.5">
        <Label htmlFor={`${prefix}-position`}>Порядок{lesson ? "" : " (пусто - в конец)"}</Label>
        <Input id={`${prefix}-position`} name="position" type="number" min={1} defaultValue={lesson?.position} aria-invalid={err.position ? true : undefined} aria-describedby={describedBy("position")} />
        <FieldMessage id={`${prefix}-position-error`} message={err.position} />
      </div>
      <div className="flex items-center gap-2">
        <input id={`${prefix}-preview`} name="isPreview" type="checkbox" defaultChecked={lesson?.isPreview} className="size-4" />
        <Label htmlFor={`${prefix}-preview`}>Превью (открыт всем вошедшим)</Label>
      </div>
      {!lesson && (
        <div className="space-y-1.5 sm:col-span-2">
          <Label htmlFor={`${prefix}-file`}>Видео (можно загрузить позже)</Label>
          <Input id={`${prefix}-file`} ref={fileRef} type="file" accept={ACCEPT} aria-describedby={`${prefix}-file-hint${fileError ? ` ${prefix}-file-error` : ""}`} />
          <p id={`${prefix}-file-hint`} className="text-xs text-muted-foreground">Форматы MP4 и WebM, не больше {maxMb} МБ.</p>
          <FieldMessage id={`${prefix}-file-error`} message={fileError} />
        </div>
      )}
      {progress !== null && (
        <div className="sm:col-span-2" role="status" aria-live="polite">
          Загрузка видео: {progress}%
          <progress className="block w-full" max={100} value={progress} aria-label="Загрузка видео" />
        </div>
      )}
      <div className="flex flex-wrap items-center gap-3 sm:col-span-2">
        <Button type="submit" disabled={busy}>{busy ? "Сохраняем…" : lesson ? "Сохранить" : "Создать урок"}</Button>
        <Button type="button" variant="ghost" onClick={onDone} disabled={busy}>Отмена</Button>
        {state.message && <Alert variant={state.ok ? "success" : "error"}>{state.message}</Alert>}
      </div>
    </form>
  );
}

function VideoUpload({ lesson, maxMb }: { lesson: LessonAdmin; maxMb: number }) {
  const [error, setError] = useState<string | null>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const router = useRouter();
  const id = `upload-${lesson.id}`;

  async function onChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    const problem = checkFile(file, maxMb);
    if (problem) return setError(problem);
    setError(null);
    setProgress(0);
    const res = await uploadVideo(lesson.id, file, setProgress);
    setProgress(null);
    if (res.ok) router.refresh();
    else setError(res.message);
  }

  return (
    <span className="inline-flex flex-col gap-1">
      <label htmlFor={id} className={`inline-flex h-9 cursor-pointer items-center rounded-md border px-3 text-sm hover:bg-accent focus-within:ring-2 focus-within:ring-ring ${progress !== null ? "pointer-events-none opacity-60" : ""}`}>
        {progress !== null ? `Загрузка ${progress}%` : lesson.hasVideo ? "Заменить видео" : "Загрузить видео"}
        <input id={id} type="file" accept={ACCEPT} className="sr-only" onChange={onChange} disabled={progress !== null} />
      </label>
      {error && <span role="alert" className="text-xs text-red-700">{error}</span>}
    </span>
  );
}

function DeleteLesson({ courseId, lesson }: { courseId: string; lesson: LessonAdmin }) {
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const router = useRouter();
  if (!confirming) return <Button type="button" variant="ghost" size="sm" onClick={() => setConfirming(true)}>Удалить</Button>;
  return (
    <span className="inline-flex flex-wrap items-center gap-2" role="group" aria-label={`Удалить урок ${lesson.title}`}>
      <span className="text-sm">Удалить урок и видео?</span>
      <Button
        type="button"
        size="sm"
        variant="destructive"
        disabled={pending}
        onClick={() =>
          start(async () => {
            const res = await deleteLessonAction(courseId, lesson.id);
            if (res.ok) router.refresh();
            else setError(res.message);
          })
        }
      >
        Да
      </Button>
      <Button type="button" size="sm" variant="ghost" onClick={() => setConfirming(false)}>Нет</Button>
      {error && <span role="alert" className="text-xs text-red-700">{error}</span>}
    </span>
  );
}

export function LessonManager({ courseId, lessons, maxMb }: { courseId: string; lessons: LessonAdmin[]; maxMb: number }) {
  const [editing, setEditing] = useState<number | "new" | null>(null);
  return (
    <div className="space-y-6">
      <section className="rounded-lg border p-4" aria-labelledby="new-lesson">
        <div className="flex items-center justify-between">
          <h2 id="new-lesson" className="text-lg font-semibold">Новый урок</h2>
          {editing !== "new" && <Button type="button" variant="outline" size="sm" onClick={() => setEditing("new")}>Добавить урок</Button>}
        </div>
        {editing === "new" && (
          <div className="mt-4">
            <LessonForm courseId={courseId} maxMb={maxMb} onDone={() => setEditing(null)} />
          </div>
        )}
      </section>
      {lessons.length === 0 ? (
        <p className="rounded-lg border border-dashed p-6 text-center text-muted-foreground">Уроков пока нет - добавьте первый.</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full min-w-[720px] text-sm">
            <caption className="sr-only">Уроки курса</caption>
            <thead className="bg-muted text-left">
              <tr>
                <th scope="col" className="p-3">№</th>
                <th scope="col" className="p-3">Название</th>
                <th scope="col" className="p-3">Длительность</th>
                <th scope="col" className="p-3">Видео</th>
                <th scope="col" className="p-3">Действия</th>
              </tr>
            </thead>
            <tbody>
              {lessons.map((l) =>
                editing === l.id ? (
                  <tr key={l.id} className="border-t">
                    <td colSpan={5} className="p-3">
                      <LessonForm courseId={courseId} lesson={l} maxMb={maxMb} onDone={() => setEditing(null)} />
                    </td>
                  </tr>
                ) : (
                  <tr key={l.id} className="border-t align-top">
                    <td className="p-3">{l.position}</td>
                    <td className="p-3">
                      {l.title}
                      <div className="mt-1 flex gap-1">
                        {l.isPreview && <Badge variant="success">превью</Badge>}
                        {!l.hasVideo && <Badge variant="warning">нет видео</Badge>}
                      </div>
                    </td>
                    <td className="p-3">{formatDuration(l.durationSeconds)}</td>
                    <td className="p-3">{l.hasVideo ? `${l.videoType?.toUpperCase()} · ${formatBytes(l.videoSize)}` : "-"}</td>
                    <td className="p-3">
                      <div className="flex flex-wrap items-start gap-1">
                        <Button type="button" variant="outline" size="sm" onClick={() => setEditing(l.id)}>Изменить</Button>
                        <VideoUpload lesson={l} maxMb={maxMb} />
                        <DeleteLesson courseId={courseId} lesson={l} />
                      </div>
                    </td>
                  </tr>
                ),
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
