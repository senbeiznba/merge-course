"use client";

import { Heart } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, useTransition } from "react";

import { enrollAction, likeAction, unenrollAction } from "@/app/actions/courses";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { PUBLIC_API_URL, PUBLIC_WS_URL } from "@/lib/config";

type Status = "offline" | "connecting" | "online" | "reconnecting";

interface Props {
  courseId: string;
  initialLikes: number;
  initialEnrolled: number;
  enrollmentId: number | null;
  loggedIn: boolean;
  canEnroll: boolean;
}

/**
 * Живые счётчики (RT-04), лайк и запись/отмена без перезагрузки (FR-02, FR-06).
 * WebSocket авторизуется одноразовым билетом из Route Handler: JWT в браузер не попадает.
 */
export function CourseLive({ courseId, initialLikes, initialEnrolled, enrollmentId, loggedIn, canEnroll }: Props) {
  const router = useRouter();
  const [likes, setLikes] = useState(initialLikes);
  const [enrolled, setEnrolled] = useState(initialEnrolled);
  const [myEnrollment, setMyEnrollment] = useState<number | null>(enrollmentId);
  const [status, setStatus] = useState<Status>(loggedIn ? "connecting" : "offline");
  const [deleted, setDeleted] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [pending, startTransition] = useTransition();
  const loginHref = `/login?next=${encodeURIComponent(`/courses/${courseId}`)}`;

  const refresh = useCallback(async () => {
    try {
      const res = await fetch(`${PUBLIC_API_URL}/courses/${encodeURIComponent(courseId)}`, { cache: "no-store" });
      if (res.status === 404) return setDeleted(true);
      if (!res.ok) return;
      const data = (await res.json()) as { likes: number; enrolledCount: number };
      setLikes(data.likes);
      setEnrolled(data.enrolledCount);
    } catch {
      /* сеть недоступна - покажет статус переподключения */
    }
  }, [courseId]);

  const refreshRef = useRef(refresh);
  useEffect(() => {
    refreshRef.current = refresh;
  }, [refresh]);

  useEffect(() => {
    if (!loggedIn) return;
    let socket: WebSocket | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let ping: ReturnType<typeof setInterval> | undefined;
    let attempt = 0;
    let everConnected = false;
    let stopped = false;

    const schedule = () => {
      if (stopped) return;
      setStatus("reconnecting");
      const delay = Math.min(30, 2 ** attempt) * 1000; // 1, 2, 4 … до 30 с
      attempt += 1;
      timer = setTimeout(connect, delay);
    };

    async function connect() {
      if (stopped) return;
      try {
        const res = await fetch("/api/ws-ticket", { method: "POST" });
        if (res.status === 401) {
          setStatus("offline");
          return;
        }
        if (!res.ok) throw new Error("ticket");
        const { ticket } = (await res.json()) as { ticket: string };
        if (stopped) return;
        socket = new WebSocket(`${PUBLIC_WS_URL}?ticket=${encodeURIComponent(ticket)}`);
        socket.onopen = () => {
          if (everConnected) void refreshRef.current(); // после восстановления перечитываем данные
          everConnected = true;
          attempt = 0;
          setStatus("online");
          ping = setInterval(() => socket?.readyState === WebSocket.OPEN && socket.send('{"type":"ping"}'), 25_000);
        };
        socket.onmessage = (event) => {
          let msg: { type?: string; courseId?: string; likes?: number; enrolled?: number };
          try {
            msg = JSON.parse(String(event.data));
          } catch {
            return;
          }
          if (msg.courseId !== courseId) return;
          if (msg.type === "course.liked" && typeof msg.likes === "number") setLikes(msg.likes);
          if ((msg.type === "enrollment.created" || msg.type === "enrollment.deleted") && typeof msg.enrolled === "number")
            setEnrolled(msg.enrolled);
          if (msg.type === "course.updated") void refreshRef.current();
          if (msg.type === "course.deleted") setDeleted(true);
        };
        socket.onclose = () => {
          clearInterval(ping);
          socket = null;
          schedule();
        };
      } catch {
        schedule();
      }
    }

    void connect();
    return () => {
      stopped = true;
      clearTimeout(timer);
      clearInterval(ping);
      socket?.close(1000);
    };
  }, [courseId, loggedIn]);

  function like() {
    if (!loggedIn) return router.push(loginHref);
    setMessage(null);
    startTransition(async () => {
      const res = await likeAction(courseId);
      if (res.ok) setLikes(res.data.likes);
      else if (res.needLogin) router.push(loginHref);
      else setMessage(res.message);
    });
  }

  function enroll() {
    if (!loggedIn) return router.push(loginHref);
    setMessage(null);
    startTransition(async () => {
      const res = await enrollAction(courseId);
      if (res.ok) {
        setMyEnrollment(res.data.enrollmentId);
        void refresh(); // точное число с сервера: +1 здесь и событие WebSocket давали двойной счёт
        router.refresh();
      } else if (res.needLogin) router.push(loginHref);
      else setMessage(res.message);
    });
  }

  function unenroll() {
    if (myEnrollment === null) return;
    setMessage(null);
    startTransition(async () => {
      const res = await unenrollAction(myEnrollment);
      setConfirming(false);
      if (res.ok) {
        setMyEnrollment(null);
        void refresh();
        router.refresh();
      } else setMessage(res.message);
    });
  }

  const statusText = { offline: "", connecting: "подключение…", online: "онлайн", reconnecting: "переподключение…" }[status];

  return (
    <div className="space-y-3">
      {deleted && <Alert variant="error">Курс удалён администратором.</Alert>}
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-sm">
        <span aria-live="polite">
          Лайков: <strong>{likes}</strong>
        </span>
        <span aria-live="polite">
          Записано: <strong>{enrolled}</strong>
        </span>
        {statusText && (
          <span className="inline-flex items-center gap-1.5 text-muted-foreground" role="status">
            <span
              aria-hidden="true"
              className={`inline-block size-2 rounded-full ${status === "online" ? "bg-emerald-500" : "bg-amber-500"}`}
            />
            {statusText}
          </span>
        )}
      </div>
      <div className="flex flex-wrap gap-3">
        <Button type="button" variant="outline" onClick={like} disabled={pending || deleted}>
          <Heart aria-hidden="true" /> Лайк
        </Button>
        {canEnroll &&
          (myEnrollment === null ? (
            <Button type="button" onClick={enroll} disabled={pending || deleted}>
              Записаться
            </Button>
          ) : confirming ? (
            <span className="inline-flex flex-wrap items-center gap-2" role="group" aria-label="Подтверждение отмены записи">
              <span className="text-sm">Отменить запись?</span>
              <Button type="button" variant="destructive" size="sm" onClick={unenroll} disabled={pending}>
                Да, отменить
              </Button>
              <Button type="button" variant="ghost" size="sm" onClick={() => setConfirming(false)} disabled={pending}>
                Нет
              </Button>
            </span>
          ) : (
            <Button type="button" variant="secondary" onClick={() => setConfirming(true)} disabled={pending}>
              Отменить запись
            </Button>
          ))}
      </div>
      {message && <Alert variant="error">{message}</Alert>}
    </div>
  );
}
