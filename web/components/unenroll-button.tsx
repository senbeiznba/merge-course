"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { unenrollAction } from "@/app/actions/courses";
import { Button } from "@/components/ui/button";

/** Отмена записи с подтверждением (FR-06). */
export function UnenrollButton({ enrollmentId, title }: { enrollmentId: number; title: string }) {
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();
  const router = useRouter();

  if (!confirming)
    return (
      <Button type="button" variant="ghost" size="sm" onClick={() => setConfirming(true)}>
        Отменить запись
      </Button>
    );
  return (
    <span className="inline-flex flex-wrap items-center gap-2" role="group" aria-label={`Отменить запись на курс ${title}`}>
      <span className="text-sm">Отменить запись?</span>
      <Button
        type="button"
        variant="destructive"
        size="sm"
        disabled={pending}
        onClick={() =>
          startTransition(async () => {
            const res = await unenrollAction(enrollmentId);
            if (res.ok) router.refresh();
            else setError(res.message);
          })
        }
      >
        Да
      </Button>
      <Button type="button" variant="ghost" size="sm" onClick={() => setConfirming(false)} disabled={pending}>
        Нет
      </Button>
      {error && <span role="alert" className="text-sm text-red-700">{error}</span>}
    </span>
  );
}
