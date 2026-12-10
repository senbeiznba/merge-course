"""Зависимости FastAPI: сессия БД, текущий пользователь по JWT, описание ошибок для /docs."""

from typing import Annotated, Any

from fastapi import Depends, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from db import get_db
from errors import AccessDenied, NotAuthenticated
from schemas import Problem
from security import CurrentUser, decode_access_token

bearer = HTTPBearer(auto_error=False, description="JWT из POST /auth/login")

DB = Annotated[Session, Depends(get_db)]


def optional_user(
    request: Request,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> CurrentUser | None:
    """Пользователь по токену или None. Недействительный токен на публичном маршруте = гость."""
    if creds is None:
        return None
    user = decode_access_token(creds.credentials)
    if user is not None:
        request.state.user = user
    return user


def current_user(
    request: Request,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> CurrentUser:
    """Нужен вход: без действительного токена - 401 (раздел 5.1)."""
    if creds is None:
        raise NotAuthenticated()
    user = decode_access_token(creds.credentials)
    if user is None:
        raise NotAuthenticated("Токен недействителен или истёк")
    request.state.user = user
    return user


def admin_user(user: Annotated[CurrentUser, Depends(current_user)]) -> CurrentUser:
    if not user.is_admin:
        raise AccessDenied("Действие доступно только администратору")
    return user


OptionalUser = Annotated[CurrentUser | None, Depends(optional_user)]
User = Annotated[CurrentUser, Depends(current_user)]
Admin = Annotated[CurrentUser, Depends(admin_user)]

Page = Annotated[int, Query(ge=1, le=100000, description="Номер страницы, от 1")]
PageSize = Annotated[int, Query(alias="page_size", ge=1, le=100, description="Размер страницы, 1-100")]

_DESCRIPTIONS = {
    401: "Нужен вход (нет или истёк токен)",
    403: "Недостаточно прав",
    404: "Не найдено",
    409: "Конфликт с текущим состоянием",
    413: "Файл больше MAX_VIDEO_MB",
    415: "Формат файла не поддерживается",
    416: "Недопустимый диапазон Range",
    422: "Ошибка валидации",
    429: "Слишком много запросов",
    502: "Модель вернула некорректный ответ",
    503: "Сервис временно недоступен",
}


def errors(*codes: int) -> dict[int | str, dict[str, Any]]:
    """Перечислить коды ошибок маршрута в OpenAPI (DOC-05)."""
    return {
        code: {
            "model": Problem,
            "description": _DESCRIPTIONS.get(code, "Ошибка"),
            "content": {"application/problem+json": {}},
        }
        for code in codes
    }
