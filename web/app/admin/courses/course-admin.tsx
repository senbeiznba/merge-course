"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useActionState, useEffect, useState, useTransition } from "react";

import { createCourseAction, deleteCourseAction, updateCourseAction } from "@/app/actions/courses";
import { Alert, FieldMessage } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { LEVEL_LABELS, type Course, type FormState } from "@/lib/types";

const initial: FormState = { ok: false };

function CourseForm({ course, onDone }: { course?: Course; onDone?: () => void }) {
  const action = course ? updateCourseAction.bind(null, course.id) : createCourseAction;
  const [state, formAction, pending] = useActionState(action, initial);
  const prefix = course ? `edit-${course.id}` : "new";
  const err = state.fieldErrors ?? {};
  const v = state.values;

  useEffect(() => {
    if (state.ok) onDone?.();
  }, [state, onDone]);

  const describedBy = (name: string) => (err[name] ? `${prefix}-${name}-error` : undefined);

  return (
    <form action={formAction} className="grid gap-4 sm:grid-cols-2" noValidate key={state.ok && !course ? state.message : undefined}>
      {!course && (
        <div className="space-y-1.5">
          <Label htmlFor={`${prefix}-id`}>id (slug)</Label>
          <Input id={`${prefix}-id`} name="id" required maxLength={64} pattern="^[a-z0-9]+(-[a-z0-9]+)*$" placeholder="python-advanced" defaultValue={v?.id} aria-invalid={err.id ? true : undefined} aria-describedby={describedBy("id")} />
          <FieldMessage id={`${prefix}-id-error`} message={err.id} />
        </div>
      )}
      <div className="space-y-1.5">
        <Label htmlFor={`${prefix}-title`}>Название</Label>
        <Input id={`${prefix}-title`} name="title" required minLength={3} maxLength={120} defaultValue={v?.title ?? course?.title} aria-invalid={err.title ? true : undefined} aria-describedby={describedBy("title")} />
        <FieldMessage id={`${prefix}-title-error`} message={err.title} />
      </div>
      <div className="space-y-1.5 sm:col-span-2">
        <Label htmlFor={`${prefix}-description`}>Описание</Label>
        <Textarea id={`${prefix}-description`} name="description" maxLength={2000} defaultValue={v?.description ?? course?.description} aria-invalid={err.description ? true : undefined} aria-describedby={describedBy("description")} />
        <FieldMessage id={`${prefix}-description-error`} message={err.description} />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor={`${prefix}-credits`}>Кредиты</Label>
        <Input id={`${prefix}-credits`} name="credits" type="number" min={1} max={60} required defaultValue={v?.credits ?? course?.credits ?? 3} aria-invalid={err.credits ? true : undefined} aria-describedby={describedBy("credits")} />
        <FieldMessage id={`${prefix}-credits-error`} message={err.credits} />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor={`${prefix}-level`}>Уровень</Label>
        <Select id={`${prefix}-level`} name="level" defaultValue={v?.level ?? course?.level ?? "beginner"}>
          {Object.entries(LEVEL_LABELS).map(([value, label]) => (
            <option key={value} value={value}>{label}</option>
          ))}
        </Select>
        <FieldMessage id={`${prefix}-level-error`} message={err.level} />
      </div>
      <div className="flex items-center gap-2">
        <input id={`${prefix}-elective`} name="isElective" type="checkbox" defaultChecked={v ? v.isElective === "on" : course?.isElective} className="size-4" />
        <Label htmlFor={`${prefix}-elective`}>Факультатив</Label>
      </div>
      <div className="flex flex-wrap items-center gap-3 sm:col-span-2">
        <Button type="submit" disabled={pending}>{pending ? "Сохраняем…" : course ? "Сохранить" : "Создать курс"}</Button>
        {course && onDone && <Button type="button" variant="ghost" onClick={onDone}>Отмена</Button>}
        {state.message && <Alert variant={state.ok ? "success" : "error"}>{state.message}</Alert>}
      </div>
    </form>
  );
}

function DeleteCourse({ course }: { course: Course }) {
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const router = useRouter();
  if (!confirming)
    return <Button type="button" variant="ghost" size="sm" onClick={() => setConfirming(true)}>Удалить</Button>;
  return (
    <span className="inline-flex flex-wrap items-center gap-2" role="group" aria-label={`Удалить курс ${course.title}`}>
      <span className="text-sm">Удалить вместе с уроками и видео?</span>
      <Button
        type="button"
        size="sm"
        variant="destructive"
        disabled={pending}
        onClick={() =>
          start(async () => {
            const res = await deleteCourseAction(course.id);
            if (res.ok) router.refresh();
            else setError(res.message);
          })
        }
      >
        Да, удалить
      </Button>
      <Button type="button" size="sm" variant="ghost" onClick={() => setConfirming(false)}>Нет</Button>
      {error && <span role="alert" className="text-sm text-red-700">{error}</span>}
    </span>
  );
}

export function CourseAdmin({ courses }: { courses: Course[] }) {
  const [editing, setEditing] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  return (
    <div className="space-y-6">
      <section className="rounded-lg border p-4" aria-labelledby="new-course">
        <div className="flex items-center justify-between">
          <h2 id="new-course" className="text-lg font-semibold">Новый курс</h2>
          <Button type="button" variant="outline" size="sm" onClick={() => setCreating((v) => !v)} aria-expanded={creating}>
            {creating ? "Скрыть форму" : "Создать курс"}
          </Button>
        </div>
        {creating && <div className="mt-4"><CourseForm /></div>}
      </section>
      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full min-w-[640px] text-sm">
          <caption className="sr-only">Курсы каталога</caption>
          <thead className="bg-muted text-left">
            <tr>
              <th scope="col" className="p-3">Курс</th>
              <th scope="col" className="p-3">Уровень</th>
              <th scope="col" className="p-3">Уроки</th>
              <th scope="col" className="p-3">Записано</th>
              <th scope="col" className="p-3">Действия</th>
            </tr>
          </thead>
          <tbody>
            {courses.map((c) => (
              <tr key={c.id} className="border-t align-top">
                {editing === c.id ? (
                  <td colSpan={5} className="p-3">
                    <p className="mb-3 font-medium">Правка: {c.id}</p>
                    <CourseForm course={c} onDone={() => setEditing(null)} />
                  </td>
                ) : (
                  <>
                    <td className="p-3">
                      <Link href={`/courses/${c.id}`} className="font-medium hover:underline">{c.title}</Link>
                      <div className="text-xs text-muted-foreground">{c.id}{c.isElective ? " · факультатив" : ""}</div>
                    </td>
                    <td className="p-3">{LEVEL_LABELS[c.level]}</td>
                    <td className="p-3">{c.lessonsCount}</td>
                    <td className="p-3">{c.enrolledCount}</td>
                    <td className="p-3">
                      <div className="flex flex-wrap gap-1">
                        <Button type="button" variant="outline" size="sm" onClick={() => setEditing(c.id)}>Изменить</Button>
                        <Button asChild variant="outline" size="sm">
                          <Link href={`/admin/courses/${c.id}/lessons`}>Уроки</Link>
                        </Button>
                        <DeleteCourse course={c} />
                      </div>
                    </td>
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
