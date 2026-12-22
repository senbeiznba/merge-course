"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { enrollAction } from "@/app/actions/courses";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";

export function EnrollPrompt({ courseId }: { courseId: string }) {
  const [message, setMessage] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();
  const router = useRouter();
  return (
    <div className="space-y-3">
      <Button
        type="button"
        disabled={pending}
        onClick={() =>
          startTransition(async () => {
            const res = await enrollAction(courseId);
            if (res.ok) router.refresh();
            else setMessage(res.message);
          })
        }
      >
        {pending ? "Записываем…" : "Записаться"}
      </Button>
      {message && <Alert variant="error">{message}</Alert>}
    </div>
  );
}
