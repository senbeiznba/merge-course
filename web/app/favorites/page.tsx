import { CourseCard } from "@/components/course-card";
import { EmptyState } from "@/components/states";
import { api } from "@/lib/api";
import { verifySession } from "@/lib/dal";
import type { Course } from "@/lib/types";

export const metadata = { title: "Избранное" };

/** Фишка «Избранное»: только свой список (владельца определяет токен). */
export default async function FavoritesPage() {
  const { token, user } = await verifySession();
  if (user.role !== "student") {
    return <EmptyState title="Избранное доступно студентам" href="/courses" action="В каталог" />;
  }
  const res = await api<Course[]>("/favorites", { token });
  if (!res.ok) throw new Error("favorites failed");
  return (
    <div className="space-y-6">
      <h1 className="text-3xl font-bold">Избранное</h1>
      {res.data.length === 0 ? (
        <EmptyState title="В избранном пока пусто" hint="Отмечайте курсы звёздочкой в каталоге." href="/courses" action="Открыть каталог" />
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {res.data.map((c) => (
            <li key={c.id}>
              <CourseCard course={c} favorite />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
