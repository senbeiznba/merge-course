import Link from "next/link";

import { Button } from "@/components/ui/button";

export function EmptyState({ title, hint, href, action }: { title: string; hint?: string; href?: string; action?: string }) {
  return (
    <div className="rounded-lg border border-dashed p-8 text-center">
      <p className="font-medium">{title}</p>
      {hint && <p className="mt-1 text-sm text-muted-foreground">{hint}</p>}
      {href && action && (
        <Button asChild className="mt-4">
          <Link href={href}>{action}</Link>
        </Button>
      )}
    </div>
  );
}

export function Forbidden() {
  return (
    <div className="mx-auto max-w-lg rounded-lg border p-8 text-center">
      <h1 className="text-2xl font-bold">Недостаточно прав</h1>
      <p className="mt-2 text-muted-foreground">Эта страница доступна только администратору.</p>
      <Button asChild className="mt-6" variant="outline">
        <Link href="/courses">В каталог</Link>
      </Button>
    </div>
  );
}

export function PageLoading({ label = "Загрузка…" }: { label?: string }) {
  return (
    <div role="status" aria-live="polite" className="space-y-4">
      <span className="sr-only">{label}</span>
      <div className="h-8 w-1/3 animate-pulse rounded bg-muted" />
      <div className="h-4 w-2/3 animate-pulse rounded bg-muted" />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {Array.from({ length: 6 }).map((_, i) => (
          <div key={i} className="h-36 animate-pulse rounded-lg bg-muted" />
        ))}
      </div>
    </div>
  );
}
