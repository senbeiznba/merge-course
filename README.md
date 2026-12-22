# Каталог курсов - финальный проект

![CI](https://github.com/senbeiznba/merge-course/actions/workflows/ci.yml/badge.svg)

Приложение для просмотра каталога учебных курсов и записи на них. Курс состоит из видеоуроков:
студент записывается, смотрит уроки с перемоткой, отмечает их пройденными и видит прогресс,
получает рекомендации AI и ищет курсы по смыслу. Администратор управляет каталогом и загружает
видео; счётчики на странице курса обновляются без перезагрузки (WebSocket).

Стек: Next.js 16 (App Router, TypeScript, Tailwind, shadcn/ui) · FastAPI (REST, GraphQL на
Strawberry, WebSocket) · PostgreSQL 18 · SQLAlchemy 2 + Alembic · Docker Compose.

## Запуск (три команды)

```bash
git clone https://github.com/senbeiznba/merge-course.git && cd merge-course
cp .env.example .env
docker compose up --build
```

Миграции и демо-данные применяются при первом старте сами. Повторный старт ничего не дублирует;
`docker compose down` + `up` сохраняют базу и видео, `docker compose down -v` даёт чистую базу
с демо-данными.

| Что | Адрес |
| --- | --- |
| Приложение | http://localhost:3000 |
| Документация API (Swagger) | http://localhost:8000/docs |
| GraphQL (GraphiQL) | http://localhost:8000/graphql |
| WebSocket | ws://localhost:8000/ws |
| Публичное развёртывание | ещё не развёрнуто (DEP-05, неделя 15) |

## Демо-аккаунты (только локально, ENV=development)

Пароль у всех: `demo-password-2026`

| E-mail | Роль | Что есть |
| --- | --- | --- |
| admin@example.test | admin | управление курсами и уроками |
| aigerim@example.test | student | 3 записи, частичный прогресс в «Основы Python» |
| daniyar@example.test | student | 2 записи |
| maria@example.test | student | без записей |

В `ENV=production` демо-пользователей нет: администратор создаётся из `ADMIN_EMAIL` и
`ADMIN_PASSWORD`, демо-пароли не работают.

## Проверка

```bash
pip install httpx websockets
python check_all.py              # против запущенного стека; последняя строка - N of N as expected
```

Переменные: `API_URL`, `WEB_URL`, `MAX_VIDEO_MB` (должен совпадать с API), `SKIP_WEB=1`.
Скрипт создаёт своих пользователей и курсы с уникальными именами и убирает за собой; его можно
запускать подряд. В CI он идёт дважды против `docker compose up --build --wait`.

Другие проверки: `ruff check api`, `cd web && npm run lint && npm run build`,
`docker compose exec api alembic check`, `docker compose exec api python reindex.py`.

## Режим AI

По умолчанию `AI_MODE=mock`: без сети и ключа, ответы детерминированы. Для живой модели подойдёт
любой OpenAI-совместимый API. Ключ живёт только в `.env`, в git его нет.

**Gemini (бесплатный ключ из Google AI Studio).** Добавьте в `.env`:

```
AI_MODE=live
OPENAI_API_KEY=ваш-ключ-gemini
OPENAI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
OPENAI_MODEL=gemini-2.5-flash
OPENAI_REASONING_EFFORT=none
OPENAI_EMBEDDING_MODEL=gemini-embedding-001
```

**OpenAI.** `AI_MODE=live` и `OPENAI_API_KEY`, остальное по умолчанию.

После смены режима или модели перезапустите API и пересчитайте эмбеддинги:
`docker compose up -d api && docker compose exec api python reindex.py`.

## Структура

```
api/        FastAPI: REST, GraphQL, WebSocket, сервисы, миграции, prompts/, seed/, reindex.py
web/        Next.js 16: страницы, Server Actions, Route Handlers, proxy.ts, DAL
docs/       PROPOSAL, ARCHITECTURE, DEMO, AI_USE, TEAM
check_all.py
docker-compose.yml, .env.example, .github/workflows/ci.yml
```

Подробности решений - в [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), сценарий показа - в
[docs/DEMO.md](docs/DEMO.md).
