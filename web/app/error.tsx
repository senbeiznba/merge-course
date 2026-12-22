"use client";

import { Button } from "@/components/ui/button";

/** UI-01: понятный текст и «Повторить» вместо белого экрана (например, при остановленном API). */
export default function ErrorPage({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <div role="alert" className="mx-auto max-w-lg rounded-lg border border-red-300 bg-red-50 p-8 text-center">
      <h1 className="text-xl font-bold text-red-900">Не удалось загрузить страницу</h1>
      <p className="mt-2 text-red-900">Сервис временно недоступен или произошла ошибка. Попробуйте ещё раз через минуту.</p>
      <Button className="mt-6" onClick={() => reset()}>Повторить</Button>
    </div>
  );
}
