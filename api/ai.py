"""AI-функции (AI-01..AI-07) и фишка «Похожие курсы».

Режим mock (по умолчанию) работает без сети и без ключа: эмбеддинг - хэшированный мешок
слов, ответы «модели» детерминированы, но проходят ту же проверку схемой, что и live.
Режим live вызывает OpenAI (или совместимый API) через официальный SDK openai.
"""

import hashlib
import json
import logging
import math
import re
import time
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any

from openai import BadRequestError
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from config import settings
from errors import ServiceError
from models import Course, CourseEmbedding, Enrollment
from security import CurrentUser, ai_requests

log = logging.getLogger("api.ai")

PROMPTS_DIR = Path(__file__).parent / "prompts"
MOCK_EMBEDDING_MODEL = "mock-bow-v2"
MOCK_CHAT_MODEL = "mock-advisor-v1"
NO_MATCH_ANSWER = "В каталоге нет подходящих курсов"
AI_TIMEOUT_SECONDS = 20
MAX_OUTPUT_TOKENS = 600


def embedding_model() -> str:
    return MOCK_EMBEDDING_MODEL if settings.ai_mode == "mock" else settings.openai_embedding_model


def chat_model() -> str:
    return MOCK_CHAT_MODEL if settings.ai_mode == "mock" else settings.openai_model


def unavailable(message: str = "Сервис AI временно недоступен, попробуйте позже") -> ServiceError:
    return ServiceError("ai-unavailable", message)


@lru_cache(maxsize=4)
def load_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def _client():
    from openai import OpenAI

    return OpenAI(
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url or None,
        timeout=AI_TIMEOUT_SECONDS,
        max_retries=1,
    )


def _require_live_key() -> None:
    if not settings.openai_api_key:
        raise unavailable("AI не настроен: на сервере не задан ключ")


# ---------------------------------------------------------------------
# Эмбеддинги
# ---------------------------------------------------------------------

_WORD = re.compile(r"[a-zа-яё0-9+#]+", re.IGNORECASE)
_STOP = {
    "и", "в", "во", "на", "по", "для", "с", "со", "к", "о", "об", "от", "из", "что", "как", "это",
    "the", "and", "for", "with", "you", "your", "are", "курс", "курса", "курсе", "курсы", "курсов",
    "хочу", "изучить", "узнать", "про", "или", "без", "мне", "есть", "какой", "какие", "где",
}


def _tokens(text: str) -> list[str]:
    words = [w.lower().replace("ё", "е") for w in _WORD.findall(text)]
    # грубая «основа»: первые 6 букв - так «программирование» и «программировать» совпадают
    return [w[:6] for w in words if len(w) >= 3 and w not in _STOP]


def mock_embed(text: str) -> list[float]:
    """Хэшированный мешок слов: одинаковые слова дают близкие векторы (AI-01).

    Вес слова 1 + ln(tf): повторы не перевешивают остальной текст. Индекс - 8 байт SHA-256
    по модулю размерности: при 1536 измерениях случайные совпадения хешей редки.
    """
    dims = settings.embedding_dimensions
    vec = [0.0] * dims
    for token, count in Counter(_tokens(text)).items():
        digest = hashlib.sha256(token.encode()).digest()
        vec[int.from_bytes(digest[:8], "big") % dims] += 1.0 + math.log(count)
    norm = math.sqrt(sum(v * v for v in vec))
    return [v / norm for v in vec] if norm else vec


def embed(texts: list[str]) -> list[list[float]]:
    if settings.ai_mode == "mock":
        return [mock_embed(t) for t in texts]
    _require_live_key()
    started = time.monotonic()
    try:
        try:
            resp = _client().embeddings.create(
                model=settings.openai_embedding_model,
                input=texts,
                dimensions=settings.embedding_dimensions,
            )
        except BadRequestError:
            # не все совместимые API (например, Gemini) принимают dimensions: берём размер модели.
            # Все векторы считает одна модель, поэтому длина у них всё равно одинаковая.
            resp = _client().embeddings.create(model=settings.openai_embedding_model, input=texts)
    except Exception as exc:
        log.warning("embedding call failed: %s", type(exc).__name__)
        raise unavailable() from exc
    usage = getattr(resp, "usage", None)
    log.info(
        "ai embeddings model=%s ms=%d tokens=%s",
        settings.openai_embedding_model,
        int((time.monotonic() - started) * 1000),
        getattr(usage, "total_tokens", "?"),
    )
    return [list(d.embedding) for d in resp.data]


def course_text(course: Course) -> str:
    return f"{course.title}\n{course.title}\n{course.description}\nУровень: {course.level}"


def content_hash(course: Course) -> str:
    key = f"{embedding_model()}|{settings.embedding_dimensions}|{course_text(course)}"
    return hashlib.sha256(key.encode()).hexdigest()


def update_course_embedding(db: Session, course: Course) -> None:
    [vector] = embed([course_text(course)])
    _upsert_embedding(db, course.id, content_hash(course), vector)
    db.commit()


def _upsert_embedding(db: Session, course_id: str, chash: str, vector: list[float]) -> None:
    stmt = pg_insert(CourseEmbedding).values(
        course_id=course_id, model=embedding_model(), content_hash=chash, embedding=vector
    )
    db.execute(
        stmt.on_conflict_do_update(
            index_elements=["course_id"],
            set_={
                "model": stmt.excluded.model,
                "content_hash": stmt.excluded.content_hash,
                "embedding": stmt.excluded.embedding,
                "updated_at": stmt.excluded.updated_at,
            },
        )
    )


def reindex(db: Session, batch: int = 50) -> int:
    """Досчитать недостающие и устаревшие эмбеддинги (другой content_hash или модель)."""
    existing = {row.course_id: (row.model, row.content_hash) for row in db.execute(
        select(CourseEmbedding.course_id, CourseEmbedding.model, CourseEmbedding.content_hash)
    )}
    stale = [
        c for c in db.scalars(select(Course).order_by(Course.id))
        if existing.get(c.id) != (embedding_model(), content_hash(c))
    ]
    for i in range(0, len(stale), batch):
        part = stale[i : i + batch]
        vectors = embed([course_text(c) for c in part])
        for course, vector in zip(part, vectors, strict=True):
            _upsert_embedding(db, course.id, content_hash(course), vector)
        db.commit()
    return len(stale)


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _ranked(db: Session, vector: list[float], exclude: set[str] | None = None) -> list[tuple[float, Course]]:
    """Близость считается в Python: эмбеддинги - массив real[] (docs/ARCHITECTURE.md)."""
    rows = db.execute(
        select(Course, CourseEmbedding.embedding)
        .join(CourseEmbedding, CourseEmbedding.course_id == Course.id)
        .where(CourseEmbedding.model == embedding_model())
    ).all()
    scored = [(_cosine(vector, emb), course) for course, emb in rows if not exclude or course.id not in exclude]
    scored.sort(key=lambda pair: (-pair[0], pair[1].id))
    return scored


def _limit_ai(actor: CurrentUser) -> None:
    ai_requests.check_and_hit(f"user:{actor.id}")


# ---------------------------------------------------------------------
# Поиск по смыслу (AI-06) и похожие курсы (фишка)
# ---------------------------------------------------------------------


def search(db: Session, actor: CurrentUser, q: str, limit: int) -> list[dict[str, Any]]:
    _limit_ai(actor)
    [vector] = embed([q])
    hits = [(s, c) for s, c in _ranked(db, vector) if s >= settings.search_min_score][:limit]
    return [{"course_id": c.id, "title": c.title, "score": round(s, 4)} for s, c in hits]


def similar(db: Session, course_id: str, limit: int) -> list[dict[str, Any]]:
    """Похожие курсы по близости эмбеддингов. Модель не вызывается: векторы уже в БД."""
    if db.get(Course, course_id) is None:
        raise ServiceError("course-not-found", "Курс не найден")
    own = db.scalar(
        select(CourseEmbedding.embedding).where(
            CourseEmbedding.course_id == course_id, CourseEmbedding.model == embedding_model()
        )
    )
    if own is None:
        return []
    hits = [(s, c) for s, c in _ranked(db, list(own), exclude={course_id}) if s > 0][:limit]
    return [
        {"course_id": c.id, "title": c.title, "level": c.level, "score": round(s, 4)} for s, c in hits
    ]


# ---------------------------------------------------------------------
# Вызов чат-модели
# ---------------------------------------------------------------------


def _chat_json(system: str, user_payload: dict[str, Any]) -> str:
    """Системная инструкция - из файла, текст пользователя - отдельным сообщением как данные."""
    _require_live_key()
    started = time.monotonic()
    try:
        extra: dict[str, Any] = {}
        if settings.openai_reasoning_effort:
            extra["reasoning_effort"] = settings.openai_reasoning_effort
        resp = _client().chat.completions.create(
            model=settings.openai_model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
            ],
            response_format={"type": "json_object"},
            max_tokens=MAX_OUTPUT_TOKENS,
            temperature=0.2,
            **extra,
        )
    except Exception as exc:
        log.warning("chat call failed: %s", type(exc).__name__)
        raise unavailable() from exc
    usage = getattr(resp, "usage", None)
    log.info(
        "ai chat model=%s ms=%d tokens=%s",
        settings.openai_model,
        int((time.monotonic() - started) * 1000),
        getattr(usage, "total_tokens", "?"),
    )
    return _strip_fences(resp.choices[0].message.content or "")


def _strip_fences(text: str) -> str:
    """Некоторые модели (Gemini) оборачивают JSON в ```json ... ``` - снимаем обёртку перед проверкой схемой."""
    text = text.strip()
    match = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    return match.group(1) if match else text


# ---------------------------------------------------------------------
# Рекомендации (AI-02, AI-03, AI-04)
# ---------------------------------------------------------------------


class RecommendationItem(BaseModel):
    course_id: str = Field(alias="courseId", min_length=1, max_length=64)
    reason: str = Field(min_length=1, max_length=300)


class RecommendationReply(BaseModel):
    recommendations: list[RecommendationItem] = Field(min_length=1, max_length=5)


def _public_course(c: Course) -> dict[str, Any]:
    # в модель уходят только публичные поля курса: ни имён, ни e-mail, ни токенов (AI-03)
    return {"id": c.id, "title": c.title, "description": c.description, "credits": c.credits, "level": c.level}


def _mock_recommend(db: Session, interests: str, candidates: list[Course]) -> str:
    allowed = {c.id for c in candidates}
    [vector] = embed([interests])
    ranked = [(s, c) for s, c in _ranked(db, vector) if c.id in allowed]
    picked = [c for s, c in ranked if s > 0][:3] or sorted(candidates, key=lambda c: (-c.likes, c.id))[:3]
    return json.dumps(
        {
            "recommendations": [
                {"courseId": c.id, "reason": f"«{c.title}» ({c.level}) подходит под указанные интересы."}
                for c in picked
            ]
        },
        ensure_ascii=False,
    )


def _validate_recommendations(raw: str, allowed: set[str]) -> list[RecommendationItem]:
    reply = RecommendationReply.model_validate_json(raw)
    ids = [r.course_id for r in reply.recommendations]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate courses")
    if not set(ids) <= allowed:
        raise ValueError("unknown or excluded course")
    return reply.recommendations


def recommend(db: Session, actor: CurrentUser, interests: str) -> dict[str, Any]:
    _limit_ai(actor)
    enrolled: set[str] = set()
    if actor.student_id is not None:
        enrolled = set(db.scalars(select(Enrollment.course_id).where(Enrollment.student_id == actor.student_id)))
    candidates = [c for c in db.scalars(select(Course).order_by(Course.id)) if c.id not in enrolled]
    if not candidates:
        raise ServiceError("ai-bad-response", "Нет курсов, которые можно порекомендовать")
    allowed = {c.id for c in candidates}

    for attempt in (1, 2):  # неверный ответ - один повторный запрос, затем 502
        if settings.ai_mode == "mock":
            raw = _mock_recommend(db, interests, candidates)
        else:
            raw = _chat_json(
                load_prompt("advisor.md"),
                {"interests": interests, "catalog": [_public_course(c) for c in candidates]},
            )
        try:
            items = _validate_recommendations(raw, allowed)
            break
        except (ValidationError, ValueError):
            log.warning("ai recommend: invalid model reply (attempt %d)", attempt)
    else:
        raise ServiceError("ai-bad-response", "Модель вернула некорректный ответ")

    titles = {c.id: c.title for c in candidates}
    return {
        "recommendations": [{"course_id": i.course_id, "title": titles[i.course_id], "reason": i.reason} for i in items],
        "mode": settings.ai_mode,
        "model": chat_model(),
    }


# ---------------------------------------------------------------------
# Ответы по каталогу - RAG (AI-07)
# ---------------------------------------------------------------------


class AskReply(BaseModel):
    answer: str = Field(min_length=1, max_length=2000)
    course_ids: list[str] = Field(default_factory=list, alias="courseIds")


def ask(db: Session, actor: CurrentUser, question: str) -> dict[str, Any]:
    _limit_ai(actor)
    [vector] = embed([question])
    hits = [(s, c) for s, c in _ranked(db, vector) if s >= settings.search_min_score][:4]
    if not hits:
        # подходящих курсов нет - фиксированная фраза без обращения к модели
        return {"answer": NO_MATCH_ANSWER, "sources": [], "mode": settings.ai_mode, "model": None}

    found = {c.id: (s, c) for s, c in hits}
    if settings.ai_mode == "mock":
        names = ", ".join(f"«{c.title}»" for _, c in hits)
        reply = AskReply(answer=f"По вашему вопросу в каталоге подходят курсы: {names}.", courseIds=list(found))
    else:
        reply = None
        for attempt in (1, 2):
            raw = _chat_json(
                load_prompt("catalog_qa.md"),
                {"question": question, "courses": [_public_course(c) for _, c in hits]},
            )
            try:
                reply = AskReply.model_validate_json(raw)
                break
            except ValidationError:
                log.warning("ai ask: invalid model reply (attempt %d)", attempt)
        if reply is None:
            raise ServiceError("ai-bad-response", "Модель вернула некорректный ответ")

    # источники - только найденные курсы; ссылки модели на другие курсы отбрасываются
    cited = [cid for cid in reply.course_ids if cid in found]
    source_ids = cited or list(found)
    sources = [
        {"course_id": cid, "title": found[cid][1].title, "score": round(found[cid][0], 4)} for cid in source_ids
    ]
    return {"answer": reply.answer, "sources": sources, "mode": settings.ai_mode, "model": chat_model()}
