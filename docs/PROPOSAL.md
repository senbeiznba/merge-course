# Предложение проекта (этап 2)

## Фишки (FX-01): 3 очка

| Фишка | Очки | Почему |
| --- | --- | --- |
| Избранное | 1 | частый сценарий «отложить курс»; затрагивает каталог, страницу курса и отдельную страницу |
| Похожие курсы | 1 | использует эмбеддинги из AI-05 без обращения к OpenAI, работает и в mock |
| Продолжить с того же места | 1 | естественно продолжает видеокурсы: плеер, прогресс, «Мои курсы» |

Норма по ТЗ: 2 очка для команды из трёх, 3 - для четырёх. Нас двое, поэтому берём три базовые
фишки на 3 очка: они закрывают любую норму. Норму для команды из двух уточняем у преподавателя.

## Данные

- `favorites (student_id, course_id)` - PK пары (уникальность), FK `ON DELETE CASCADE`, индекс по
  `course_id`.
- `lesson_positions (student_id, lesson_id, position_seconds, updated_at)` - PK пары,
  `CHECK position_seconds BETWEEN 0 AND 21600`, индекс `(student_id, updated_at)` для «последнего урока».
- Похожие курсы - таблица `course_embeddings` (AI-05).

### ER-диаграмма: уроки и фишки

```mermaid
erDiagram
  courses ||--o{ lessons : "CASCADE"
  lessons ||--o{ lesson_progress : "CASCADE"
  students ||--o{ lesson_progress : "CASCADE"
  students ||--o{ favorites : "CASCADE"
  courses ||--o{ favorites : "CASCADE"
  students ||--o{ lesson_positions : "CASCADE"
  lessons ||--o{ lesson_positions : "CASCADE"
  courses ||--o| course_embeddings : "CASCADE"

  lessons { int id PK varchar course_id FK int position int duration_seconds bool is_preview varchar video_key UK }
  lesson_progress { int student_id PK,FK int lesson_id PK,FK timestamptz completed_at }
  favorites { int student_id PK,FK varchar course_id PK,FK timestamptz created_at }
  lesson_positions { int student_id PK,FK int lesson_id PK,FK int position_seconds timestamptz updated_at }
  course_embeddings { varchar course_id PK,FK varchar model varchar content_hash real_array embedding }
```

Полная схема всех таблиц - в [ARCHITECTURE.md](ARCHITECTURE.md).

### Схема архитектуры

```mermaid
flowchart LR
  B[Браузер] -- "страницы, Server Actions, Route Handlers" --> W[Next.js 16 :3000]
  B -- "WebSocket /ws?ticket=…" --> A
  W -- "REST / GraphQL, Bearer JWT" --> A[FastAPI :8000]
  A --> D[(PostgreSQL 18)]
  A --> V[(том videos)]
  A -. "AI_MODE=live" .-> O[OpenAI API]
```

## Страницы и маршруты

| Фишка | Страницы | Маршруты и права |
| --- | --- | --- |
| Избранное | `/favorites`; звезда в каталоге и на `/courses/[id]` | `GET /favorites`, `GET /favorites/ids`, `PUT/DELETE /favorites/{courseId}` - студент, только свой список |
| Похожие | блок на `/courses/[id]` | `GET /courses/{id}/similar?limit=4` - все |
| Продолжить | плеер на `/courses/[id]/lessons/[lessonId]`, кнопка «Продолжить» в «Мои курсы» | `GET/PUT /lessons/{id}/position` - студент с доступом к уроку; `resume*` в прогрессе |

Отрицательные сценарии в check_all.py: избранное гостем - 401, несуществующий курс - 404, admin -
403; похожие с `limit=0` - 422 и несуществующий курс - 404; позиция больше длительности - 422, без
доступа - 403, admin - 403.

## Риски

| Риск | Что делаем |
| --- | --- |
| Позиция пишется слишком часто | не чаще раза в 15 с и при паузе |
| Похожие курсы пустые, если нет эмбеддингов | seed и `reindex.py` считают их при старте |
| Mock-эмбеддинги дают случайные совпадения | 1536 измерений, порог 0.22 (ARCHITECTURE, решение 5) |

## Кто что делает по неделям

| Неделя | 37134-jpg (Frontend + DevOps) | senbeiznba (Backend + Data/Security + AI) |
| --- | --- | --- |
| 11 | админка курсов и уроков, форма загрузки видео; Docker Compose, тома, CI | CRUD курсов и уроков, загрузка видео, миграции lessons, SEC-11, SEC-14 |
| 12 | плеер, живые счётчики, «Мои курсы» | выдача видео с Range, прогресс, WebSocket; check_all.py: WS и N+1 |
| 13 | страница /assistant, избранное | рекомендации mock/live, маршруты избранного и права фишек |
| 14 | «Продолжить», блок «Похожие курсы», публичное развёртывание | позиция просмотра, поиск, RAG, похожие курсы, аудит зависимостей |
