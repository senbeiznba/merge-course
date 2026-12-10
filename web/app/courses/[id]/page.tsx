import { CheckCircle2, Lock, PlayCircle } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { CourseLive } from "@/app/courses/[id]/course-live";
import { FavoriteButton } from "@/components/favorite-button";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ProgressBar } from "@/components/ui/progress";
import { api } from "@/lib/api";
import { getSession } from "@/lib/dal";
import { formatDuration, lessonsWord } from "@/lib/format";
import { LEVEL_LABELS, type Course, type EnrollmentDetails, type LessonAdmin, type LessonPublic, type Progress } from "@/lib/types";

type Params = Promise<{ id: string }>;

async function loadCourse(id: string): Promise<Course | null> {
  const res = await api<Course>(`/courses/${encodeURIComponent(id)}`);
  if (res.ok) return res.data;
  if (res.status === 404 || res.status === 422) return null;
  throw new Error("course failed");
}

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { id } = await params;
  const course = await loadCourse(id).catch(() => null);
  return course ? { title: course.title, description: course.description.slice(0, 160) } : { title: "Курс не найден" };
}

export default async function CoursePage({ params }: { params: Params }) {
  const { id } = await params;
  const course = await loadCourse(id);
  if (!course) notFound();

  const { session } = await getSession();
  const token = session?.token;
  const isAdmin = session?.user.role === "admin";
  const studentId = session?.user.studentId ?? null;

  const [lessonsRes, progressRes, enrollmentsRes, favRes, similarRes] = await Promise.all([
    api<(LessonPublic | LessonAdmin)[]>(`/courses/${encodeURIComponent(id)}/lessons`, { token }),
    token ? api<Progress>(`/courses/${encodeURIComponent(id)}/progress`, { token }) : null,
    token && studentId ? api<EnrollmentDetails[]>(`/students/${studentId}/enrollments`, { token }) : null,
    token && studentId ? api<string[]>("/favorites/ids", { token }) : null,
    api<{ courseId: string; title: string; score: number }[]>(`/courses/${encodeURIComponent(id)}/similar`, { query: { limit: 4 } }),
  ]);

  const lessons = (lessonsRes.ok ? lessonsRes.data : []).filter((l) => !("hasVideo" in l) || l.hasVideo);
  const progress = progressRes?.ok ? progressRes.data : null;
  const enrollment = enrollmentsRes?.ok ? enrollmentsRes.data.find((e) => e.courseId === id) ?? null : null;
  const favorite = favRes?.ok ? favRes.data.includes(id) : undefined;
  const similar = similarRes.ok ? similarRes.data : [];
  const enrolled = enrollment !== null;
  const done = new Set(progress?.completedLessonIds ?? []);
  const nextLesson = progress?.resumeLessonId ?? progress?.nextLessonId ?? lessons[0]?.id ?? null;
  const started = (progress?.completedLessons ?? 0) > 0 || (progress?.resumePositionSeconds ?? 0) > 0;

  return (
    <div className="grid gap-8 lg:grid-cols-[1fr_320px]">
      <div className="space-y-6">
        <div className="space-y-3">
          <div className="flex flex-wrap gap-2">
            <Badge variant="secondary">{LEVEL_LABELS[course.level]}</Badge>
            <Badge variant="outline">{course.isElective ? "Факультатив" : "Обязательный"}</Badge>
            <Badge variant="outline">{course.credits} кредитов</Badge>
          </div>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <h1 className="text-3xl font-bold">{course.title}</h1>
            {favorite !== undefined && <FavoriteButton courseId={course.id} initial={favorite} />}
          </div>
          {/* SEC-05: описание выводится как текст, React экранирует его */}
          <p className="whitespace-pre-line text-lg text-muted-foreground">{course.description}</p>
        </div>

        <CourseLive
          courseId={course.id}
          initialLikes={course.likes}
          initialEnrolled={course.enrolledCount}
          enrollmentId={enrollment?.id ?? null}
          loggedIn={Boolean(session)}
          canEnroll={!isAdmin}
        />

        <section aria-labelledby="lessons-title" className="space-y-3">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 id="lessons-title" className="text-xl font-semibold">
              Уроки ({lessons.length} {lessonsWord(lessons.length)}, {formatDuration(course.durationSeconds)})
            </h2>
            {isAdmin && (
              <Link href={`/admin/courses/${course.id}/lessons`} className="text-sm hover:underline">
                Управлять уроками
              </Link>
            )}
          </div>
          {enrolled && progress && progress.totalLessons > 0 && (
            <div className="space-y-2 rounded-lg border p-4">
              <div className="flex justify-between text-sm">
                <span>Пройдено {progress.completedLessons} из {progress.totalLessons}</span>
                <span>{progress.percent}%</span>
              </div>
              <ProgressBar value={progress.percent} label="Прогресс по курсу" />
              {nextLesson && (
                <Button asChild className="mt-2">
                  <Link
                    href={`/courses/${course.id}/lessons/${nextLesson}${progress.resumeLessonId === nextLesson && progress.resumePositionSeconds ? `?t=${progress.resumePositionSeconds}` : ""}`}
                  >
                    {started ? "Продолжить" : "Начать"}
                  </Link>
                </Button>
              )}
            </div>
          )}
          {lessons.length === 0 ? (
            <p className="rounded-lg border border-dashed p-6 text-center text-muted-foreground">
              Уроки скоро появятся.
            </p>
          ) : (
            <ol className="divide-y rounded-lg border">
              {lessons.map((lesson) => {
                const open = isAdmin || enrolled || lesson.isPreview;
                const completed = done.has(lesson.id);
                return (
                  <li key={lesson.id} className="flex items-center gap-3 p-3">
                    {completed ? (
                      <CheckCircle2 className="size-5 shrink-0 text-emerald-600" aria-label="Пройден" />
                    ) : open ? (
                      <PlayCircle className="size-5 shrink-0 text-primary" aria-hidden="true" />
                    ) : (
                      <Lock className="size-5 shrink-0 text-muted-foreground" aria-label="Закрыт: нужна запись" />
                    )}
                    <span className="w-6 shrink-0 text-sm text-muted-foreground">{lesson.position}.</span>
                    <Link href={`/courses/${course.id}/lessons/${lesson.id}`} className="flex-1 hover:underline">
                      {lesson.title}
                    </Link>
                    {lesson.isPreview && <Badge variant="success">Превью</Badge>}
                    {completed && <span className="sr-only">пройден</span>}
                    <span className="shrink-0 text-sm text-muted-foreground">{formatDuration(lesson.durationSeconds)}</span>
                  </li>
                );
              })}
            </ol>
          )}
        </section>
      </div>

      <aside aria-labelledby="similar-title">
        <Card>
          <CardHeader>
            <CardTitle id="similar-title">Похожие курсы</CardTitle>
          </CardHeader>
          <CardContent>
            {similar.length === 0 ? (
              <p className="text-sm text-muted-foreground">Похожих курсов пока нет.</p>
            ) : (
              <ul className="space-y-2">
                {similar.map((s) => (
                  <li key={s.courseId}>
                    <Link href={`/courses/${s.courseId}`} className="hover:underline">
                      {s.title}
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </aside>
    </div>
  );
}
