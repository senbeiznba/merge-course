import { ChevronLeft, ChevronRight } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { EnrollPrompt } from "@/app/courses/[id]/lessons/[lessonId]/enroll-prompt";
import { LessonPlayer } from "@/app/courses/[id]/lessons/[lessonId]/player";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { verifySession } from "@/lib/dal";
import { formatDuration } from "@/lib/format";
import type { Course, EnrollmentDetails, Lesson, LessonAdmin, LessonPublic, Progress } from "@/lib/types";

type Params = Promise<{ id: string; lessonId: string }>;
type Search = Promise<Record<string, string | string[] | undefined>>;

export const metadata: Metadata = { title: "Урок" };

export default async function LessonPage({ params, searchParams }: { params: Params; searchParams: Search }) {
  const { id, lessonId: rawLessonId } = await params;
  const lessonId = Number.parseInt(rawLessonId, 10);
  if (!Number.isInteger(lessonId) || lessonId < 1) notFound();
  const session = await verifySession();
  const { token, user } = session;

  const courseRes = await api<Course>(`/courses/${encodeURIComponent(id)}`);
  if (!courseRes.ok) notFound();
  const course = courseRes.data;
  const lessonRes = await api<Lesson>(`/lessons/${lessonId}`, { token });

  if (!lessonRes.ok && lessonRes.status === 403) {
    return (
      <div className="mx-auto max-w-lg space-y-4 rounded-lg border p-8 text-center">
        <h1 className="text-2xl font-bold">Нужна запись</h1>
        <p className="text-muted-foreground">
          Этот урок доступен студентам, записанным на курс «{course.title}».
        </p>
        <div className="flex justify-center">
          {user.role === "student" ? <EnrollPrompt courseId={course.id} /> : null}
        </div>
        <Link href={`/courses/${course.id}`} className="text-sm hover:underline">
          Вернуться к курсу
        </Link>
      </div>
    );
  }
  if (!lessonRes.ok) notFound();
  const lesson = lessonRes.data;
  if (lesson.courseId !== course.id) notFound();

  const isStudent = user.role === "student";
  const [listRes, progressRes, positionRes, enrollRes] = await Promise.all([
    api<(LessonPublic | LessonAdmin)[]>(`/courses/${encodeURIComponent(id)}/lessons`, { token }),
    isStudent ? api<Progress>(`/courses/${encodeURIComponent(id)}/progress`, { token }) : null,
    isStudent ? api<{ positionSeconds: number }>(`/lessons/${lessonId}/position`, { token }) : null,
    isStudent && user.studentId ? api<EnrollmentDetails[]>(`/students/${user.studentId}/enrollments`, { token }) : null,
  ]);
  const lessons = (listRes.ok ? listRes.data : []).filter((l) => !("hasVideo" in l) || l.hasVideo);
  const index = lessons.findIndex((l) => l.id === lesson.id);
  const prev = index > 0 ? lessons[index - 1] : null;
  const next = index >= 0 && index < lessons.length - 1 ? lessons[index + 1] : null;
  const progress = progressRes?.ok ? progressRes.data : null;
  const enrolled = Boolean(enrollRes?.ok && enrollRes.data.some((e) => e.courseId === course.id));
  const sp = await searchParams;
  const t = Number(Array.isArray(sp.t) ? sp.t[0] : sp.t);
  const startAt = Number.isFinite(t) && t > 0 ? t : positionRes?.ok ? positionRes.data.positionSeconds : 0;

  return (
    <div className="space-y-6">
      <nav aria-label="Навигация по курсу" className="text-sm">
        <Link href={`/courses/${course.id}`} className="hover:underline">← {course.title}</Link>
      </nav>
      <div className="space-y-1">
        <h1 className="text-2xl font-bold sm:text-3xl">
          {lesson.position}. {lesson.title}
        </h1>
        <p className="text-sm text-muted-foreground">Длительность: {formatDuration(lesson.durationSeconds)}</p>
      </div>
      <LessonPlayer
        lessonId={lesson.id}
        startAt={startAt}
        completed={progress?.completedLessonIds.includes(lesson.id) ?? false}
        canMark={isStudent && enrolled}
        canSavePosition={isStudent}
      />
      {lesson.description && <p className="whitespace-pre-line">{lesson.description}</p>}
      <div className="flex flex-wrap justify-between gap-3 border-t pt-4">
        {prev ? (
          <Button asChild variant="outline">
            <Link href={`/courses/${course.id}/lessons/${prev.id}`}>
              <ChevronLeft aria-hidden="true" /> {prev.title}
            </Link>
          </Button>
        ) : (
          <span />
        )}
        {next && (
          <Button asChild variant="outline">
            <Link href={`/courses/${course.id}/lessons/${next.id}`}>
              {next.title} <ChevronRight aria-hidden="true" />
            </Link>
          </Button>
        )}
      </div>
    </div>
  );
}
