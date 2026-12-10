"""Хранение и выдача видеофайлов (VID-03, VID-04, SEC-14).

Файлы лежат в VIDEO_DIR под именем <UUID>.<mp4|webm>; имя от клиента нигде не используется.
Каталог не раздаётся как статика: файл отдаёт только маршрут GET /lessons/{id}/video.
"""

import logging
import os
import re
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

from config import settings
from errors import ServiceError

log = logging.getLogger("api.videos")

CHUNK = 1024 * 1024  # 1 МиБ
MIME = {"mp4": "video/mp4", "webm": "video/webm"}
WEBM_MAGIC = b"\x1a\x45\xdf\xa3"
_KEY_RE = re.compile(r"^[0-9a-f]{32}\.(mp4|webm)$")


def video_dir() -> Path:
    path = Path(settings.video_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


def path_for(key: str) -> Path:
    # key генерирует сервер, но всё равно проверяем формат: никаких «..» и слешей
    if not _KEY_RE.match(key):
        raise ValueError("bad video key")
    return video_dir() / key


def new_key(ext: str) -> str:
    return f"{uuid.uuid4().hex}.{ext}"


def sniff(head: bytes) -> str | None:
    """Формат по сигнатуре: MP4 - 'ftyp' в байтах 4-7, WebM - 1A 45 DF A3 в начале."""
    if len(head) >= 8 and head[4:8] == b"ftyp":
        return "mp4"
    if head[:4] == WEBM_MAGIC:
        return "webm"
    return None


def delete_quietly(key: str | None) -> None:
    if not key:
        return
    try:
        path_for(key).unlink(missing_ok=True)
    except OSError:
        log.warning("could not delete video file for a removed lesson")


async def receive_upload(chunks: AsyncIterator[bytes], content_length: int | None) -> tuple[str, str, int]:
    """Принять тело запроса потоком в VIDEO_DIR.

    Пишет во временный файл, проверяет сигнатуру и размер, при успехе переименовывает в
    <uuid>.<ext>. Возвращает (key, type, size). При ошибке недописанный файл удаляется.
    """
    limit = settings.max_video_bytes
    if content_length is not None and content_length > limit:
        await _drain(chunks, limit)
        raise ServiceError("video-too-large", f"Файл больше {settings.max_video_mb} МБ")

    directory = video_dir()
    tmp = directory / f".upload-{uuid.uuid4().hex}.part"
    size = 0
    head = b""
    kind: str | None = None
    too_large = False
    try:
        with open(tmp, "wb") as out:
            async for chunk in chunks:
                if not chunk:
                    continue
                size += len(chunk)
                if size > limit:
                    too_large = True
                    break
                if kind is None:
                    head += chunk[: max(0, 8 - len(head))]
                    if len(head) >= 8:
                        kind = sniff(head)
                        if kind is None:
                            break
                out.write(chunk)
        if too_large:
            await _drain(chunks, limit)
            raise ServiceError("video-too-large", f"Файл больше {settings.max_video_mb} МБ")
        if kind is None:
            kind = sniff(head)
        if kind is None:
            await _drain(chunks, limit)
            raise ServiceError("unsupported-video-type", "Поддерживаются только MP4 и WebM")
        key = new_key(kind)
        os.replace(tmp, path_for(key))
        return key, kind, size
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


async def _drain(chunks: AsyncIterator[bytes], limit: int) -> None:
    """Дочитать остаток тела, не сохраняя его, чтобы клиент получил ответ, а не обрыв.

    Дочитываем не больше лимита: дальше соединение просто закроется.
    """
    read = 0
    try:
        async for chunk in chunks:
            read += len(chunk)
            if read > limit * 2:
                break
    except Exception:
        pass


# ---------- выдача с HTTP Range ----------


class RangeNotSatisfiable(Exception):
    pass


def parse_range(header: str | None, size: int) -> tuple[int, int] | None:
    """Разобрать Range: bytes=a-b | a- | -n. None - отдать файл целиком.

    Несколько диапазонов через запятую не поддерживаем и отдаём файл целиком (RFC 9110
    разрешает игнорировать Range). Недопустимый диапазон - RangeNotSatisfiable (416).
    """
    if not header:
        return None
    header = header.strip()
    if not header.startswith("bytes="):
        raise RangeNotSatisfiable()
    spec = header[len("bytes="):].strip()
    if "," in spec:
        return None
    m = re.fullmatch(r"(\d*)-(\d*)", spec)
    if not m or (m.group(1) == "" and m.group(2) == ""):
        raise RangeNotSatisfiable()
    start_s, end_s = m.groups()
    if start_s == "":
        suffix = int(end_s)
        if suffix == 0 or size == 0:
            raise RangeNotSatisfiable()
        return max(0, size - suffix), size - 1
    start = int(start_s)
    end = int(end_s) if end_s else size - 1
    if start >= size or end < start:
        raise RangeNotSatisfiable()
    return start, min(end, size - 1)


def iter_file(path: Path, start: int, length: int) -> Iterator[bytes]:
    with open(path, "rb") as f:
        f.seek(start)
        remaining = length
        while remaining > 0:
            data = f.read(min(CHUNK, remaining))
            if not data:
                break
            remaining -= len(data)
            yield data
