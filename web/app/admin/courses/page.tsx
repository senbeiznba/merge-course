import { CourseAdmin } from "@/app/admin/courses/course-admin";
import { EmptyState, Forbidden } from "@/components/states";
import { api } from "@/lib/api";
import { verifyAdmin } from "@/lib/dal";
import type { Course } from "@/lib/types";

export const metadata = { title: "Управление курсами" };

export default async function AdminCoursesPage() {
  const session = await verifyAdmin();
  if (!session) return <Forbidden />;
  const courses: Course[] = [];
  for (let page = 1; page <= 20; page++) {
    const res = await api<Course[]>("/courses", { query: { page, page_size: 100, sort: "title" } });
    if (!res.ok) throw new Error("courses failed");
    courses.push(...res.data);
    if (res.data.length < 100) break;
  }
  return (
    <div className="space-y-6">
      <h1 className="text-3xl font-bold">Управление курсами</h1>
      {courses.length === 0 && <EmptyState title="Курсов пока нет" hint="Создайте первый курс формой выше." />}
      <CourseAdmin courses={courses} />
    </div>
  );
}
