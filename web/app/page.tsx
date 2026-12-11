import Link from "next/link";

import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";

interface Stats {
  courses: number;
  students: number;
  enrollments: number;
  likes: number;
  lessons: number;
}

export default async function HomePage() {
  // главная не падает, если API остановлен: просто без статистики
  const res = await api<Stats>("/stats/courses").catch(() => null);
  const stats = res?.ok ? res.data : null;
  return (
    <div className="space-y-10">
      <section className="space-y-4">
        <h1 className="text-3xl font-bold sm:text-4xl">Учитесь по видеоурокам в своём темпе</h1>
        <p className="max-w-2xl text-lg text-muted-foreground">
          Выбирайте курс в каталоге, записывайтесь, смотрите уроки и отмечайте пройденные. AI-помощник подскажет,
          с чего начать.
        </p>
        <div className="flex flex-wrap gap-3">
          <Button asChild size="lg"><Link href="/courses">Открыть каталог</Link></Button>
          <Button asChild size="lg" variant="outline"><Link href="/assistant">Спросить AI</Link></Button>
        </div>
      </section>
      {stats && (
        <section aria-label="Статистика каталога" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["Курсов", stats.courses],
            ["Видеоуроков", stats.lessons],
            ["Студентов", stats.students],
            ["Записей на курсы", stats.enrollments],
          ].map(([label, value]) => (
            <Card key={label}>
              <CardHeader>
                <CardTitle className="text-3xl">{value}</CardTitle>
                <CardDescription>{label}</CardDescription>
              </CardHeader>
            </Card>
          ))}
        </section>
      )}
    </div>
  );
}
