import Link from "next/link";
import { notFound } from "next/navigation";

import { LessonManager } from "@/app/admin/courses/[id]/lessons/lesson-manager";
import { Forbidden } from "@/components/states";
import { api } from "@/lib/api";
import { verifyAdmin } from "@/lib/dal";
import type { Course, LessonAdmin } from "@/lib/types";

export const metadata = { title: "Уроки курса" };

export default async function AdminLessonsPage({ params }: { params: Promise<{ id: string }> }) {
  const session = await verifyAdmin();
  if (!session) return <Forbidden />;
  const { id } = await params;
  const courseRes = await api<Course>(`/courses/${encodeURIComponent(id)}`);
  if (!courseRes.ok) notFound();
  const lessonsRes = await api<LessonAdmin[]>(`/courses/${encodeURIComponent(id)}/lessons`, { token: session.token });
  if (!lessonsRes.ok) throw new Error("lessons failed");
  const maxMb = Number(process.env.MAX_VIDEO_MB ?? "50");
  return (
    <div className="space-y-6">
      <nav className="text-sm"><Link href="/admin/courses" className="hover:underline">← Все курсы</Link></nav>
      <h1 className="text-3xl font-bold">Уроки: {courseRes.data.title}</h1>
      <LessonManager courseId={id} lessons={lessonsRes.data} maxMb={maxMb} />
    </div>
  );
}
