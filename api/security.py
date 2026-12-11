"""Пароли (Argon2id), JWT и ограничители частоты запросов.

Счётчики попыток входа и запросов к AI хранятся в памяти процесса: API работает в одном
экземпляре (раздел 2). Почему так и что будет при двух экземплярах - docs/ARCHITECTURE.md.
"""

import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from config import settings
from errors import RateLimited

password_hash = PasswordHash((Argon2Hasher(),))

# Хеш случайного пароля: для несуществующего e-mail всё равно выполняется verify,
# поэтому ответ приходит за то же время, что и для неверного пароля (SEC-03).
DUMMY_HASH = password_hash.hash(secrets.token_urlsafe(32))

ALGORITHM = "HS256"


@dataclass(frozen=True)
class CurrentUser:
    id: int
    role: str
    student_id: int | None
    email: str

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed: str | None) -> bool:
    return password_hash.verify(password, hashed or DUMMY_HASH) and hashed is not None


def create_access_token(user_id: int, role: str, student_id: int | None, email: str) -> tuple[str, int]:
    expires_in = settings.access_token_minutes * 60
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "role": role,
        "sid": student_id,
        "email": email,
        "iat": now,
        "exp": now + timedelta(seconds=expires_in),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM), expires_in


def decode_access_token(token: str) -> CurrentUser | None:
    try:
        payload = jwt.decode(
            token, settings.secret_key, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]}
        )
        return CurrentUser(
            id=int(payload["sub"]),
            role=str(payload.get("role", "student")),
            student_id=payload.get("sid"),
            email=str(payload.get("email", "")),
        )
    except (jwt.PyJWTError, ValueError, TypeError):
        return None


class SlidingWindowLimiter:
    """Не больше limit событий за window секунд на ключ."""

    def __init__(self, limit: int, window: float):
        self.limit = limit
        self.window = window
        self._events: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        events = self._events.setdefault(key, deque())
        while events and events[0] <= now - self.window:
            events.popleft()
        return events

    def retry_after(self, key: str) -> int | None:
        """Секунд до разблокировки, если лимит исчерпан, иначе None."""
        now = time.monotonic()
        with self._lock:
            events = self._prune(key, now)
            if len(events) >= self.limit:
                return int(events[0] + self.window - now) + 1
            return None

    def hit(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            self._prune(key, now).append(now)

    def check_and_hit(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            events = self._prune(key, now)
            if len(events) >= self.limit:
                raise RateLimited(int(events[0] + self.window - now) + 1)
            events.append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._events.pop(key, None)


# SEC-03: не больше 5 неудачных попыток за 15 минут на один e-mail
login_failures = SlidingWindowLimiter(limit=5, window=15 * 60)
# AI-04: не больше 10 запросов в минуту на пользователя к /ai/recommend, /ai/ask и /search
ai_requests = SlidingWindowLimiter(limit=10, window=60)
