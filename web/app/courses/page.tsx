import Link from "next/link";
import { Suspense } from "react";

import { CatalogFilters } from "@/app/courses/filters";
import { CourseCard } from "@/components/course-card";
import { EmptyState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { getSession } from "@/lib/dal";
import type { Course } from "@/lib/types";

export const metadata = { title: "Каталог" };

const PAGE_SIZE = 12;
const LEVELS = new Set(["beginner", "intermediate", "advanced"]);

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

function one(v: string | string[] | undefined): string | undefined {
  return Array.isArray(v) ? v[0] : v;
}

/** Каталог (FR-01): первую страницу читает Server Component. */
export default async function CoursesPage({ searchParams }: { searchParams: SearchParams }) {
  const sp = await searchParams;
  const level = one(sp.level);
  const elective = one(sp.is_elective);
  const sort = one(sp.sort) === "title" ? "title" : "popular";
  const page = Math.max(1, Number.parseInt(one(sp.page) ?? "1", 10) || 1);
  const query = {
    page,
    page_size: PAGE_SIZE,
    sort,
    level: level && LEVELS.has(level) ? level : undefined,
    is_elective: elective === "true" || elective === "false" ? elective : undefined,
  };

  const res = await api<Course[]>("/courses", { query });
  if (!res.ok) throw new Error("catalog failed");
  const courses = res.data;
  const total = Number(res.headers.get("X-Total-Count") ?? courses.length);
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  const { session } = await getSession();
  let favorites: Set<string> | null = null;
  if (session?.user.role === "student") {
    const fav = await api<string[]>("/favorites/ids", { token: session.token }).catch(() => null);
    favorites = new Set(fav?.ok ? fav.data : []);
  }

  const pageHref = (p: number) => {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) if (v !== undefined && k !== "page_size") params.set(k, String(v));
    params.set("page", String(p));
    return `/courses?${params.toString()}`;
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold">Каталог курсов</h1>
        <p className="text-muted-foreground">Найдено курсов: {total}</p>
      </div>
      <Suspense>
        <CatalogFilters />
      </Suspense>
      {courses.length === 0 ? (
        <EmptyState title="Курсов с такими условиями нет" hint="Сбросьте фильтры или выберите другой уровень." href="/courses" action="Сбросить фильтры" />
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {courses.map((course) => (
            <li key={course.id}>
              <CourseCard course={course} favorite={favorites ? favorites.has(course.id) : undefined} />
            </li>
          ))}
        </ul>
      )}
      {pages > 1 && (
        <nav aria-label="Страницы каталога" className="flex items-center justify-center gap-3">
          {page > 1 ? (
            <Button asChild variant="outline"><Link href={pageHref(page - 1)}>Назад</Link></Button>
          ) : (
            <Button variant="outline" disabled>Назад</Button>
          )}
          <span className="text-sm">Страница {page} из {pages}</span>
          {page < pages ? (
            <Button asChild variant="outline"><Link href={pageHref(page + 1)}>Вперёд</Link></Button>
          ) : (
            <Button variant="outline" disabled>Вперёд</Button>
          )}
        </nav>
      )}
    </div>
  );
}
