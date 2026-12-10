"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useTransition } from "react";

import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";

/** Фильтр и сортировка каталога - Client Component (FR-01): меняет адрес, данные читает сервер. */
export function CatalogFilters() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const [pending, startTransition] = useTransition();

  function update(key: string, value: string) {
    const next = new URLSearchParams(params.toString());
    if (value) next.set(key, value);
    else next.delete(key);
    next.delete("page");
    startTransition(() => router.push(`${pathname}?${next.toString()}`));
  }

  return (
    <div className="grid gap-4 sm:grid-cols-3" aria-busy={pending}>
      <div className="space-y-1.5">
        <Label htmlFor="level">Уровень</Label>
        <Select id="level" value={params.get("level") ?? ""} onChange={(e) => update("level", e.target.value)}>
          <option value="">Любой</option>
          <option value="beginner">Начальный</option>
          <option value="intermediate">Средний</option>
          <option value="advanced">Продвинутый</option>
        </Select>
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="is_elective">Тип курса</Label>
        <Select id="is_elective" value={params.get("is_elective") ?? ""} onChange={(e) => update("is_elective", e.target.value)}>
          <option value="">Все</option>
          <option value="false">Обязательные</option>
          <option value="true">Факультативы</option>
        </Select>
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="sort">Сортировка</Label>
        <Select id="sort" value={params.get("sort") ?? "popular"} onChange={(e) => update("sort", e.target.value)}>
          <option value="popular">Популярные</option>
          <option value="title">По названию</option>
        </Select>
      </div>
      {pending && <p role="status" className="text-sm text-muted-foreground sm:col-span-3">Обновляем список…</p>}
    </div>
  );
}
