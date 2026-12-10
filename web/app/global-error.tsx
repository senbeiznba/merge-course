"use client";

export default function GlobalError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <html lang="ru">
      <body style={{ fontFamily: "system-ui, sans-serif", padding: "3rem", textAlign: "center" }}>
        <div role="alert">
          <h1>Не удалось загрузить приложение</h1>
          <p>Сервис временно недоступен. Попробуйте ещё раз через минуту.</p>
          <button type="button" onClick={() => reset()} style={{ padding: "0.5rem 1rem", marginTop: "1rem" }}>
            Повторить
          </button>
        </div>
      </body>
    </html>
  );
}
