"use client";

import { Star } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { favoriteAction } from "@/app/actions/courses";
import { Button } from "@/components/ui/button";

/** Фишка «Избранное»: звёздочка в каталоге и на странице курса. */
export function FavoriteButton({ courseId, initial, compact = false }: { courseId: string; initial: boolean; compact?: boolean }) {
  const [favorite, setFavorite] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();
  const router = useRouter();
  const pathname = usePathname();

  function toggle() {
    const next = !favorite;
    setError(null);
    startTransition(async () => {
      const res = await favoriteAction(courseId, next);
      if (res.ok) setFavorite(next);
      else if (res.needLogin) router.push(`/login?next=${encodeURIComponent(pathname)}`);
      else setError(res.message);
    });
  }

  const label = favorite ? "Убрать из избранного" : "В избранное";
  return (
    <span className="inline-flex flex-col items-end">
      <Button
        type="button"
        variant={compact ? "ghost" : "outline"}
        size={compact ? "icon" : "default"}
        onClick={toggle}
        disabled={pending}
        aria-pressed={favorite}
        aria-label={compact ? label : undefined}
        title={label}
      >
        <Star className={favorite ? "fill-amber-400 text-amber-500" : ""} aria-hidden="true" />
        {!compact && label}
      </Button>
      {error && <span role="alert" className="text-xs text-red-700">{error}</span>}
    </span>
  );
}
