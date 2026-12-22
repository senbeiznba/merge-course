"""Реальное время: одноразовые билеты и рассылка событий по WebSocket (RT-01..RT-03).

Реестр соединений и билеты живут в памяти процесса. При двух экземплярах API событие
увидят только клиенты того экземпляра, где оно произошло - см. docs/ARCHITECTURE.md.
"""

import asyncio
import json
import logging
import secrets
import threading
import time
from collections import defaultdict
from typing import Any

from fastapi import WebSocket

log = logging.getLogger("api.realtime")

TICKET_TTL_SECONDS = 30
MAX_CONNECTIONS_PER_USER = 5
MAX_MESSAGE_BYTES = 1024


class TicketStore:
    def __init__(self) -> None:
        self._tickets: dict[str, tuple[int, float]] = {}
        self._lock = threading.Lock()

    def issue(self, user_id: int) -> str:
        ticket = secrets.token_urlsafe(32)
        now = time.monotonic()
        with self._lock:
            # заодно выбрасываем просроченные билеты
            for key in [k for k, (_, exp) in self._tickets.items() if exp < now]:
                del self._tickets[key]
            self._tickets[ticket] = (user_id, now + TICKET_TTL_SECONDS)
        return ticket

    def consume(self, ticket: str | None) -> int | None:
        """Билет работает один раз: при проверке он сразу удаляется."""
        if not ticket:
            return None
        with self._lock:
            entry = self._tickets.pop(ticket, None)
        if entry is None:
            return None
        user_id, expires = entry
        return user_id if expires >= time.monotonic() else None


class Hub:
    def __init__(self) -> None:
        self._connections: dict[int, set[WebSocket]] = defaultdict(set)
        self.loop: asyncio.AbstractEventLoop | None = None

    def count(self, user_id: int) -> int:
        return len(self._connections.get(user_id, ()))

    def add(self, user_id: int, ws: WebSocket) -> None:
        self._connections[user_id].add(ws)

    def remove(self, user_id: int, ws: WebSocket) -> None:
        conns = self._connections.get(user_id)
        if conns is not None:
            conns.discard(ws)
            if not conns:
                del self._connections[user_id]

    @property
    def total(self) -> int:
        return sum(len(c) for c in self._connections.values())

    async def broadcast(self, message: dict[str, Any]) -> None:
        text = json.dumps(message, ensure_ascii=False)
        for user_id, conns in list(self._connections.items()):
            for ws in list(conns):
                try:
                    await asyncio.wait_for(ws.send_text(text), timeout=2)
                except Exception:  # сбой одного клиента не мешает остальным (RT-03)
                    self.remove(user_id, ws)


tickets = TicketStore()
hub = Hub()


def publish(event_type: str, **data: Any) -> None:
    """Отправить событие всем подключённым. Вызывается только после фиксации транзакции.

    Работает и из потока пула (синхронные обработчики FastAPI), и из цикла событий.
    В событиях нет персональных данных: только id курсов и счётчики.
    """
    loop = hub.loop
    if loop is None or loop.is_closed():
        return
    message = {"type": event_type, **data}
    try:
        asyncio.run_coroutine_threadsafe(hub.broadcast(message), loop)
    except RuntimeError:
        log.warning("event %s dropped: loop is not running", event_type)
