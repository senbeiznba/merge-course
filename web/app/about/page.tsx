export const metadata = { title: "О проекте" };

export default function AboutPage() {
  return (
    <article className="prose max-w-2xl space-y-4">
      <h1 className="text-3xl font-bold">О проекте</h1>
      <p>
        Приложение для просмотра каталога учебных курсов и записи на них. Курс состоит из видеоуроков: студент
        записывается, смотрит уроки с перемоткой, отмечает их пройденными и видит прогресс.
      </p>
      <p>
        Frontend - Next.js 16 (App Router), backend - FastAPI с REST, GraphQL и WebSocket, данные - PostgreSQL.
        Вход по JWT: токен хранится в httpOnly-cookie и в JavaScript браузера не попадает.
      </p>
    </article>
  );
}
