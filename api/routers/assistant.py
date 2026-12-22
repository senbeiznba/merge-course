from typing import Annotated

from fastapi import APIRouter, Query

import ai
from deps import DB, User, errors
from schemas import AskIn, AskOut, RecommendIn, RecommendOut, SearchHit

router = APIRouter(tags=["ai"])


@router.get(
    "/search",
    response_model=list[SearchHit],
    summary="Поиск курсов по смыслу (косинусная близость эмбеддингов)",
    responses=errors(401, 422, 429, 503),
)
def search(
    user: User,
    db: DB,
    q: Annotated[str, Query(min_length=2, max_length=200)],
    limit: Annotated[int, Query(ge=1, le=10)] = 5,
):
    return ai.search(db, user, q.strip(), limit)


@router.post(
    "/ai/recommend",
    response_model=RecommendOut,
    summary="Рекомендации курсов по интересам",
    responses=errors(401, 422, 429, 502, 503),
)
def recommend(data: RecommendIn, user: User, db: DB):
    return ai.recommend(db, user, data.interests)


@router.post(
    "/ai/ask",
    response_model=AskOut,
    summary="Вопрос по каталогу (RAG): ответ только по найденным курсам, с источниками",
    responses=errors(401, 422, 429, 502, 503),
)
def ask(data: AskIn, user: User, db: DB):
    return ai.ask(db, user, data.question)
