"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, useTransition } from "react";

import { savePositionAction, setProgressAction } from "@/app/actions/lessons";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";

interface Props {
  lessonId: number;
  startAt: number;
  completed: boolean;
  /** отметка «пройден» - только записанный студент */
  canMark: boolean;
  /** позиция просмотра - студент с доступом к уроку (фишка) */
  canSavePosition: boolean;
}

const SAVE_EVERY_SECONDS = 15;

/**
 * Плеер урока (VID-07). Видео отдаёт Route Handler /api/lessons/[id]/video на том же адресе,
 * что и страница: он проверяет сессию и передаёт Range в API. Перемотка работает через 206.
 */
export function LessonPlayer({ lessonId, startAt, completed: initialCompleted, canMark, canSavePosition }: Props) {
  const video = useRef<HTMLVideoElement>(null);
  const lastSaved = useRef(0);
  const [completed, setCompleted] = useState(initialCompleted);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();
  const router = useRouter();

  const applied = useRef(false);

  function onLoadedMetadata() {
    const el = video.current;
    if (!el || applied.current) return;
    applied.current = true;
    if (startAt > 0 && startAt < el.duration) el.currentTime = startAt;
  }

  useEffect(() => {
    lastSaved.current = Date.now();
    applied.current = false;
    // <video> из серверного HTML может загрузить метаданные до гидрации React -
    // тогда onLoadedMetadata уже не сработает, и позицию надо выставить здесь.
    if ((video.current?.readyState ?? 0) >= 1) onLoadedMetadata();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lessonId]);

  function save(force = false) {
    const el = video.current;
    if (!el || !canSavePosition) return;
    const now = Date.now();
    if (!force && now - lastSaved.current < SAVE_EVERY_SECONDS * 1000) return;
    lastSaved.current = now;
    void savePositionAction(lessonId, el.currentTime);
  }

  function onError() {
    const code = video.current?.error?.code;
    setError(
      code === 4
        ? "Видео не удалось загрузить: файл недоступен или формат не поддерживается браузером."
        : "Ошибка загрузки видео. Проверьте соединение и обновите страницу.",
    );
  }

  function toggle() {
    const next = !completed;
    setMessage(null);
    startTransition(async () => {
      const res = await setProgressAction(lessonId, next);
      if (res.ok) {
        setCompleted(next);
        router.refresh();
      } else setMessage(res.message);
    });
  }

  return (
    <div className="space-y-4">
      <div className="overflow-hidden rounded-lg bg-black">
        <video
          ref={video}
          key={lessonId}
          className="aspect-video w-full"
          src={`/api/lessons/${lessonId}/video`}
          controls
          preload="metadata"
          playsInline
          onLoadedMetadata={onLoadedMetadata}
          onTimeUpdate={() => save(false)}
          onPause={() => save(true)}
          onError={onError}
        >
          Ваш браузер не поддерживает воспроизведение видео.
        </video>
      </div>
      {error && <Alert variant="error">{error}</Alert>}
      {canMark && (
        <div className="flex flex-wrap items-center gap-3">
          <Button
            type="button"
            variant={completed ? "secondary" : "default"}
            onClick={toggle}
            disabled={pending}
            aria-pressed={completed}
          >
            {completed ? "✓ Пройден (снять отметку)" : "Отметить пройденным"}
          </Button>
          {message && <span role="alert" className="text-sm text-red-700">{message}</span>}
        </div>
      )}
    </div>
  );
}
