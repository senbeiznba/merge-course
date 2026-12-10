import Link from "next/link";

import { EmptyState } from "@/components/states";
import { UnenrollButton } from "@/components/unenroll-button";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ProgressBar } from "@/components/ui/progress";
import { graphql } from "@/lib/api";
import { verifySession } from "@/lib/dal";

export const metadata = { title: "Мои курсы" };

/** FR-05: записи одним GraphQL-запросом - курс, дата записи и прогресс (без N+1, API-05). */
const MY_COURSES = /* GraphQL */ `
  query MyCourses {
    me {
      role
      student {
        enrollments {
          id
          enrolledAt
          course { id title lessonsCount }
          progress { completedLessons totalLessons percent nextLessonId resumeLessonId resumePositionSeconds }
        }
      }
    }
  }
`;

interface MyCoursesData {
  me: {
    role: string;
    student: {
      enrollments: {
        id: string;
        enrolledAt: string;
        course: { id: string; title: string; lessonsCount: number } | null;
        progress: {
          completedLessons: number;
          totalLessons: number;
          percent: number;
          nextLessonId: string | null;
          resumeLessonId: string | null;
          resumePositionSeconds: number;
        };
      }[];
    } | null;
  };
}

export default async function MyCoursesPage() {
  const { token } = await verifySession();
  const { data, errors } = await graphql<MyCoursesData>(MY_COURSES, token);
  if (!data) throw new Error(errors?.[0]?.message ?? "my courses failed");
  const enrollments = data.me.student?.enrollments ?? [];

  return (
    <div className="space-y-6">
      <h1 className="text-3xl font-bold">Мои курсы</h1>
      {data.me.role === "admin" && !data.me.student ? (
        <EmptyState title="У администратора нет записей на курсы" href="/admin/courses" action="Управление курсами" />
      ) : enrollments.length === 0 ? (
        <EmptyState title="Вы пока не записаны ни на один курс" hint="Выберите курс в каталоге и нажмите «Записаться»." href="/courses" action="Перейти в каталог" />
      ) : (
        <ul className="grid gap-4 md:grid-cols-2">
          {enrollments.map((e) => {
            if (!e.course) return null;
            const p = e.progress;
            const lessonId = p.resumeLessonId ?? p.nextLessonId;
            const href = lessonId
              ? `/courses/${e.course.id}/lessons/${lessonId}${p.resumeLessonId && p.resumePositionSeconds ? `?t=${p.resumePositionSeconds}` : ""}`
              : `/courses/${e.course.id}`;
            return (
              <li key={e.id}>
                <Card className="h-full">
                  <CardHeader>
                    <CardTitle className="text-base">
                      <Link href={`/courses/${e.course.id}`} className="hover:underline">{e.course.title}</Link>
                    </CardTitle>
                    <p className="text-xs text-muted-foreground">
                      Запись от {new Date(e.enrolledAt).toLocaleDateString("ru-RU")}
                    </p>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    {p.totalLessons > 0 ? (
                      <>
                        <div className="flex justify-between text-sm">
                          <span>Пройдено {p.completedLessons} из {p.totalLessons}</span>
                          <span>{p.percent}%</span>
                        </div>
                        <ProgressBar value={p.percent} label={`Прогресс по курсу ${e.course.title}`} />
                      </>
                    ) : (
                      <p className="text-sm text-muted-foreground">Уроки ещё не опубликованы.</p>
                    )}
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      {p.totalLessons > 0 && (
                        <Button asChild size="sm">
                          <Link href={href}>{p.percent === 100 ? "Повторить" : p.completedLessons || p.resumePositionSeconds ? "Продолжить" : "Начать"}</Link>
                        </Button>
                      )}
                      <UnenrollButton enrollmentId={Number(e.id)} title={e.course.title} />
                    </div>
                  </CardContent>
                </Card>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
