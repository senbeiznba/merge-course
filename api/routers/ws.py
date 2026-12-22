"""WebSocket-канал событий (RT-01..RT-03)."""

import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from config import settings
from deps import User, errors
from realtime import MAX_CONNECTIONS_PER_USER, MAX_MESSAGE_BYTES, TICKET_TTL_SECONDS, hub, tickets
from schemas import TicketOut

log = logging.getLogger("api.ws")
router = APIRouter(tags=["realtime"])


@router.post(
    "/ws/ticket",
    response_model=TicketOut,
    summary="Одноразовый билет для подключения к /ws (живёт 30 секунд)",
    responses=errors(401),
)
def issue_ticket(user: User):
    return TicketOut(ticket=tickets.issue(user.id), expires_in=TICKET_TTL_SECONDS)


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, ticket: str | None = None):
    # Защита от Cross-Site WebSocket Hijacking: Origin рукопожатия - только наш frontend
    origin = websocket.headers.get("origin")
    if origin != settings.frontend_origin:
        log.warning("ws denied: foreign origin")
        await websocket.close(code=4403)  # до accept - это HTTP 403 на рукопожатии
        return
    user_id = tickets.consume(ticket)
    if user_id is None:
        log.warning("ws denied: missing or used ticket")
        await websocket.close(code=4401)
        return
    await websocket.accept()
    if hub.count(user_id) >= MAX_CONNECTIONS_PER_USER:
        log.warning("ws denied: too many connections user=%s", user_id)
        await websocket.close(code=4429)
        return
    hub.add(user_id, websocket)
    try:
        await websocket.send_text(json.dumps({"type": "hello"}))
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                break
            text = message.get("text")
            if text is None or len(text.encode()) > MAX_MESSAGE_BYTES:
                await websocket.close(code=1008)
                break
            try:
                payload = json.loads(text)
            except ValueError:
                payload = None
            if payload != {"type": "ping"}:
                await websocket.close(code=1008)
                break
            await websocket.send_text(json.dumps({"type": "pong"}))
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        hub.remove(user_id, websocket)  # закрытые и оборванные соединения сразу из реестра
