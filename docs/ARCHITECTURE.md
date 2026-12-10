# Архитектура

## Схема

```mermaid
flowchart LR
  B[Браузер] -- "HTML, Server Actions,\nRoute Handlers (cookie session)" --> W[Next.js 16<br/>web:3000]
  B -- "публичное чтение (CORS)" --> A
  B -- "WebSocket /ws?ticket=…" --> A
  W -- "REST / GraphQL\nAuthorization: Bearer JWT" --> A[FastAPI<br/>api:8000]
  A -- "SQLAlchemy 2 / psycopg 3" --> D[(PostgreSQL 18)]
  A -- "файлы видео" --> V[(том videos<br/>/data/videos)]
  A -- "AI_MODE=live" --> O[OpenAI API]
```

- Браузер ходит в FastAPI напрямую только за публичным чтением (перечитать счётчики курса после
  переподключения) и по WebSocket. Всё, что требует входа, идёт через Server Actions или Route
  Handlers Next.js: они читают httpOnly-cookie `session` и вызывают API с `Authorization: Bearer`.
- Видео для плеера отдаёт Route Handler `/api/lessons/[id]/video` на адресе frontend; загрузка идёт
  через `PUT` на тот же адрес и передаётся в API потоком.
- Секреты (`SECRET_KEY`, `OPENAI_API_KEY`, пароль БД) есть только в окружении сервисов api и db.
  В web нет ни одного секрета; `NEXT_PUBLIC_WS_URL` - публичный адрес.

### Слои backend

| Модуль | Назначение |
| --- | --- |
| `routers/*.py` | HTTP: схемы, коды, заголовки. Никаких правил |
| `graphql_api.py` | GraphQL: типы, DataLoader, перевод ошибок в userErrors |
| `services.py` | все правила: регистрация, вход, записи, курсы, уроки, прогресс, фишки, права (`can_access_student`) |
| `ai.py` | эмбеддинги, поиск, рекомендации, RAG, похожие курсы |
| `videos.py` | приём файла потоком, сигнатуры, разбор Range |
| `realtime.py` | билеты и реестр WebSocket-соединений |
| `problem.py` | RFC 9457 для всех ошибок |

## ER-диаграмма

```mermaid
erDiagram
  courses ||--o{ enrollments : "RESTRICT"
  students ||--o{ enrollments : "CASCADE"
  students ||--o| users : "CASCADE"
  courses ||--o{ lessons : "CASCADE"
  lessons ||--o{ lesson_progress : "CASCADE"
  students ||--o{ lesson_progress : "CASCADE"
  courses ||--o| course_embeddings : "CASCADE"
  students ||--o{ favorites : "CASCADE"
  courses ||--o{ favorites : "CASCADE"
  students ||--o{ lesson_positions : "CASCADE"
  lessons ||--o{ lesson_positions : "CASCADE"

  courses { varchar id PK "slug, CHECK" varchar title "3-120" varchar description "<=2000" int credits ">0" varchar level "CHECK" bool is_elective int likes ">=0" }
  students { int id PK varchar name "2-100" varchar email UK "lower" int age }
  users { int id PK varchar email UK varchar password_hash "Argon2id" varchar role "student|admin" int student_id UK,FK }
  enrollments { int id PK varchar course_id FK int student_id FK timestamptz enrolled_at }
  lessons { int id PK varchar course_id FK int position ">=1" varchar title int duration_seconds "1-21600" bool is_preview varchar video_key UK varchar video_type int8 video_size }
  lesson_progress { int student_id PK,FK int lesson_id PK,FK timestamptz completed_at }
  course_embeddings { varchar course_id PK,FK varchar model varchar content_hash real_array embedding timestamptz updated_at }
  favorites { int student_id PK,FK varchar course_id PK,FK timestamptz created_at }
  lesson_positions { int student_id PK,FK int lesson_id PK,FK int position_seconds "0-21600" timestamptz updated_at }
```

Ограничения: `UNIQUE (course_id, student_id)` в enrollments; CHECK «три поля видео либо все пусты,
либо все заполнены» в lessons; индексы на всех внешних ключах, на `level`, `is_elective`, `title`,
`(likes, id)` и `(course_id, position, id)`. Имена ограничений задаёт `naming_convention` в `db.py`;
по ним `services.commit()` переводит `IntegrityError` в ошибки предметной области. Миграции:
`0001` ядро, `0002` уроки и прогресс, `0003` эмбеддинги, `0004` фишки.

## Права доступа

Таблица 5.1 ТЗ действует без изменений. Маршруты фишек и служебные маршруты, которых нет в ТЗ:

| Маршрут | Доступ | Успех | Ошибки кроме 401, 403 |
| --- | --- | --- | --- |
| GET /courses/{id}/similar?limit= | все | 200 | 404 course-not-found; 422 |
| GET /favorites, GET /favorites/ids | студент (свой список по токену) | 200 | - |
| PUT /favorites/{courseId} | студент | 201 (добавлен), 200 (уже был) | 404 course-not-found |
| DELETE /favorites/{courseId} | студент | 204 | 404 course-not-found |
| GET /lessons/{id}/position | студент с доступом к уроку | 200 | 404 lesson-not-found |
| PUT /lessons/{id}/position | студент с доступом к уроку | 200 | 404 lesson-not-found; 422 (больше длительности) |

У админа нет профиля студента, поэтому избранное и позиция для него - 403. `GET /courses/{id}/progress`
дополнительно отдаёт `resumeLessonId` и `resumePositionSeconds` (фишка), права не меняются.
GraphQL: `Progress.resumeLessonId`, `Progress.resumePositionSeconds` - те же права, что у
`Enrollment.progress` (владелец, admin).

Страницы: `/favorites` - вошедший (студенту список, админу пояснение). Права проверяются в API; на
frontend DAL проверяет сессию и роль на странице и в каждом Server Action, `proxy.ts` только делает
ранний редирект.

## Решения: что выбрали - почему - что отвергли

### 1. Чужой объект - 403, а не 404

**Выбрали** 403 для всех строк «владелец, admin»: `GET /students/{id}`, `/students/{id}/enrollments`,
`DELETE /enrollments/{id}`, `POST /enrollments` за другого. Для студента проверка прав идёт **до**
поиска объекта: чужой id даёт 403 и когда объект есть, и когда его нет, - ответ не раскрывает
существование (admin для несуществующего получает 404).
**Почему:** id в нашем API последовательные, скрывать их существование 404-м почти бесполезно, а 403
честнее для клиента и совпадает с GraphQL («чужой - ошибка доступа»). Одна функция
`can_access_student` обслуживает REST и GraphQL.
**Отвергли** 404 (лекция 9: уместен, когда сам факт существования - тайна, например приватные
ресурсы с угадываемыми именами). Исключение: `DELETE /enrollments/{id}` с несуществующим id - 404,
так как запись сначала надо найти, чтобы узнать владельца.

### 2. Счётчик попыток входа - в памяти процесса

**Выбрали** скользящее окно в памяти (`security.SlidingWindowLimiter`): не больше 5 неудач за
15 минут на e-mail, затем 429 с `Retry-After`. Неверный e-mail проверяется против `DUMMY_HASH`,
поэтому время ответа одинаковое.
**Почему:** API работает в одном экземпляре (раздел 2 ТЗ), лишняя зависимость не нужна.
**Минусы:** при перезапуске счётчики обнуляются; при двух экземплярах каждый считает свои попытки -
лимит фактически умножается на число экземпляров. Лечится общим хранилищем: Redis (`INCR` + `EXPIRE`)
или таблица в PostgreSQL. Ограничение только по e-mail позволяет злоумышленнику заблокировать вход
чужому адресу (DoS) и не мешает перебору одного пароля по многим адресам; в реальной системе
добавляют лимит по IP и CAPTCHA после нескольких неудач.
**Отвергли** Redis сейчас (лишний сервис) и таблицу в БД (запись на каждую неудачу).

### 3. WebSocket авторизуется одноразовым билетом

**Выбрали:** страница вызывает Route Handler `POST /api/ws-ticket`; он с токеном из cookie вызывает
`POST /ws/ticket` и получает `secrets.token_urlsafe(32)`, который живёт 30 секунд и работает один
раз. Браузер подключается к `/ws?ticket=…`. Сервер проверяет `Origin` рукопожатия (защита от
Cross-Site WebSocket Hijacking) и закрывает соединение кодом 4401 до `accept` (HTTP 403).
**Почему JWT нельзя в адрес:** адрес попадает в журналы прокси и сервера, историю браузера и
`Referer`; JWT живёт 15 минут и даёт доступ ко всему API. Кроме того, JWT лежит в httpOnly-cookie и
JavaScript его не видит. Билет одноразовый и короткий, а строку запроса мы ещё и вырезаем из журнала.
**Отвергли** cookie на WebSocket напрямую (cookie у API не используется, CORS без credentials) и
передачу токена первым сообщением (соединение уже открыто до проверки).

### 4. Рассылка событий при двух экземплярах API

**Сейчас:** реестр соединений - словарь в памяти процесса; `services` после фиксации транзакции
вызывает `realtime.publish`, который ставит рассылку в цикл событий.
**Что сломается:** событие увидят только клиенты того экземпляра, где оно произошло; билет,
выданный одним экземпляром, не примет другой.
**Как лечат:** PostgreSQL `LISTEN/NOTIFY` (каждый экземпляр слушает канал и рассылает своим клиентам;
не нужен новый сервис) или Redis Pub/Sub; билеты - в Redis или в таблице с TTL. Выбрали бы
`LISTEN/NOTIFY`, пока нагрузка небольшая.

### 5. Эмбеддинги - массив real[] и близость в Python; порог 0.22

**Выбрали** `course_embeddings.embedding real[]` и косинус в Python: каталог - десятки курсов, расчёт
занимает миллисекунды. Вектор строится из title, description и level; `content_hash` включает
модель и размерность, поэтому `reindex.py` пересчитывает и изменённые курсы, и всё после перехода
mock → live. После создания или правки курса эмбеддинг обновляется, сбой расчёта не отменяет
сохранение.
**Отвергли** pgvector: нужен другой образ БД и расширение, а выигрыш появляется на тысячах строк.
При росте каталога переходим на `vector(1536)` с HNSW-индексом без изменения API.
**Порог `SEARCH_MIN_SCORE=0.22`.** Подбирали на 15 запросах в mock (1536 измерений):
настоящие совпадения дают 0.25-0.69 («контейнеры» → DevOps 0.25, «алгоритмы сортировки» → 0.43,
«базы данных и SQL» → 0.61), запросы без темы («погода в Алматы», «рецепт борща») - 0.0, случайные
совпадения хешей при 1024 измерениях доходили до 0.21. Отсюда 0.22. В live у
text-embedding-3-small близость родственных текстов обычно 0.3-0.6, а несвязанных - 0.05-0.2, поэтому
порог годится и там; перепроверить тремя-пятью запросами из DEMO.md после `AI_MODE=live`.

### 6. Загрузка и выдача видео

**Загрузка:** `PUT /lessons/{id}/video`, тело - сам файл (не multipart). Права и существование урока
проверяются зависимостями **до** чтения тела; тело читается из `request.stream()` кусками, пишется во
временный файл `.upload-<uuid>.part` с подсчётом байтов; формат - по сигнатуре (MP4: `ftyp` в байтах
4-7, WebM: `1A 45 DF A3`), `Content-Type` и имя файла от клиента игнорируются. Превышение
`MAX_VIDEO_MB` или неверная сигнатура - запись прекращается, файл удаляется, остаток тела
дочитывается без сохранения, чтобы клиент получил 413/415, а не обрыв. Итоговое имя - `<uuid>.mp4|webm`;
если запись в БД не удалась, файл удаляется; старый файл удаляется только после фиксации нового.
**Лимиты Next.js:** Server Actions принимают до 1 МБ, а тело, прошедшее через `proxy.ts`, копируется в
память и режется на 10 МБ. Поэтому файл идёт через Route Handler `/api/lessons/[id]/video`, который
исключён из matcher `proxy.ts` и передаёт `request.body` в API потоком (`duplex: "half"`).
**Выдача:** `GET /lessons/{id}/video` разбирает `Range` сам (`bytes=a-b`, `a-`, `-n`), отдаёт 206 с
`Content-Range` или 416 с `Content-Range: bytes */size`; `Cache-Control: private`, `nosniff`.
`VIDEO_DIR` не раздаётся как статика. Route Handler на frontend проверяет cookie (без неё 401) и
пробрасывает `Range` и ответ потоком.
**Два экземпляра API:** файлы лежат на локальном томе одного сервера - второй экземпляр их не
увидит. Нужен общий том (NFS) или объектное хранилище (S3) с выдачей по подписанным ссылкам.
**Отвергли** `FileResponse` (меньше контроля над 416 в формате Problem Details) и `UploadFile`
(FastAPI принимает весь multipart до проверки прав).

### 7. JWT в httpOnly-cookie, DAL с запросом /me

**Выбрали:** cookie `session` (httpOnly, Secure, SameSite=Lax) хранит JWT; DAL на каждой странице
вызывает `GET /me` (через `cache()` - один раз на рендер). В JWT есть `role` и `sid` (id профиля
студента), поэтому API не ходит в БД ради прав - это экономит запрос в «Мои курсы» (API-05).
**Минус:** смена роли вступает в силу через 15 минут (отзыва токенов нет - раздел 2).
**Отвергли** проверку подписи JWT в Next.js: тогда `SECRET_KEY` пришлось бы держать и во frontend.

### 8. CSRF

Server Actions Next.js сравнивают `Origin` с `Host` (или `X-Forwarded-Host`) и отклоняют чужие;
Route Handlers, которые меняют данные (`PUT` видео, `POST` билет), сверяют `Origin` с
`FRONTEND_ORIGIN` сами (нет или чужой - 403). `SameSite=Lax` не отправляет cookie на межсайтовые
`POST`. API cookie не использует, `allow_credentials=False`.

### 9. Mock-режим AI проходит ту же проверку, что и live

В mock «модель» возвращает JSON-строку, и она проходит ту же схему Pydantic и проверки (курсы есть в
каталоге, без повторов, без уже записанных), что ответ OpenAI. Поэтому check_all.py проверяет
реальную логику без ключа. Эмбеддинг в mock - хэшированный мешок слов с «основой» из первых 6 букв.

## Выбор библиотек

| Библиотека | Зачем | Почему не альтернатива |
| --- | --- | --- |
| PyJWT, pwdlib[argon2] | JWT и Argon2id (лекция 9) | python-jose не обновляется |
| openai | официальный SDK, совместим с OpenRouter через `OPENAI_BASE_URL` | - |
| @radix-ui/react-slot, class-variance-authority, clsx, tailwind-merge, lucide-react | компоненты в стиле shadcn/ui (код компонентов лежит в `web/components/ui`) | CLI shadcn требует сети при сборке |
| server-only | запрещает импорт `lib/api.ts`, `lib/dal.ts` в клиентский код | - |

## Известные ограничения

- Нет подтверждения e-mail, восстановления пароля, второго фактора; токен живёт 15 минут, refresh и
  отзыва нет; лайк просто увеличивает счётчик (раздел 2 ТЗ).
- Один экземпляр API: лимиты, билеты, реестр WebSocket и видео - локальные (решения 2, 4, 6).
- Видео не перекодируется: браузер должен уметь формат загруженного файла (H.264/AAC в MP4,
  VP8/VP9 в WebM).
- `Range` с несколькими диапазонами обслуживается целым файлом (RFC 9110 это разрешает).
- Mock-поиск находит курсы только по общим словам; поиск «по смыслу» без совпадения слов работает в
  live.
- Строгая CSP со `strict-dynamic` и nonce требует динамического рендера всех страниц.

## Зависимости (SEC-13)

`pip-audit -r api/requirements.txt` и `npm audit --omit=dev` на 10.12.2026 - уязвимостей нет;
исключений нет. Прогон повторяется в CI.
