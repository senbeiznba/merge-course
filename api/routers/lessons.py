from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

import services
import videos
from deps import DB, Admin, User, errors
from problem import problem
from schemas import LessonOut, LessonUpdate, PositionIn, PositionOut, ProgressIn, ProgressOut

router = APIRouter(tags=["lessons"])


def _out(lesson) -> LessonOut:
    return LessonOut.model_validate(lesson, from_attributes=True)


@router.get(
    "/lessons/{lesson_id}",
    response_model=LessonOut,
    summary="Урок: admin, записанный студент; превью - любой вошедший",
    responses=errors(401, 403, 404, 422),
)
def get_lesson(lesson_id: int, user: User, db: DB):
    return _out(services.get_lesson(db, user, lesson_id))


@router.put(
    "/lessons/{lesson_id}",
    response_model=LessonOut,
    summary="Изменить урок (admin)",
    responses=errors(401, 403, 404, 422),
)
def update_lesson(lesson_id: int, data: LessonUpdate, user: Admin, db: DB):
    return _out(services.update_lesson(db, user, lesson_id, data.model_dump()))


@router.delete(
    "/lessons/{lesson_id}",
    status_code=204,
    summary="Удалить урок вместе с прогрессом и файлом (admin)",
    responses=errors(401, 403, 404),
)
def delete_lesson(lesson_id: int, user: Admin, db: DB):
    services.delete_lesson(db, user, lesson_id)
    return Response(status_code=204)


@router.put(
    "/lessons/{lesson_id}/video",
    response_model=LessonOut,
    summary="Загрузить или заменить видео урока: тело запроса - сам файл MP4 или WebM (admin)",
    responses=errors(401, 403, 404, 413, 415),
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"video/mp4": {"schema": {"type": "string", "format": "binary"}},
                        "video/webm": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
async def upload_video(lesson_id: int, request: Request, user: Admin, db: DB):
    # SEC-14: права (зависимость Admin) и существование урока проверены ДО чтения тела.
    # Тело читается потоком из request.stream(); Content-Type и имя файла не используются.
    await run_in_threadpool(services.check_lesson_upload, db, user, lesson_id)
    length_header = request.headers.get("content-length")
    content_length = int(length_header) if length_header and length_header.isdigit() else None
    key, kind, size = await videos.receive_upload(request.stream(), content_length)
    lesson = await run_in_threadpool(services.attach_video, db, lesson_id, key, kind, size)
    return _out(lesson)


@router.get(
    "/lessons/{lesson_id}/video",
    summary="Видео урока с поддержкой HTTP Range (права как у GET /lessons/{id})",
    responses={
        200: {"content": {"video/mp4": {}, "video/webm": {}}, "description": "Файл целиком"},
        206: {"description": "Часть файла по Range"},
        **errors(401, 403, 404, 416),
    },
    response_class=StreamingResponse,
)
def get_video(lesson_id: int, request: Request, user: User, db: DB):
    path, kind, size = services.video_for_download(db, user, lesson_id)
    headers = {
        "Accept-Ranges": "bytes",
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, max-age=0",
    }
    try:
        rng = videos.parse_range(request.headers.get("range"), size)
    except videos.RangeNotSatisfiable:
        return problem(
            request,
            "range-not-satisfiable",
            "Диапазон вне файла",
            headers={**headers, "Content-Range": f"bytes */{size}"},
        )
    if rng is None:
        headers["Content-Length"] = str(size)
        return StreamingResponse(videos.iter_file(path, 0, size), media_type=videos.MIME[kind], headers=headers)
    start, end = rng
    length = end - start + 1
    headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    headers["Content-Length"] = str(length)
    return StreamingResponse(
        videos.iter_file(path, start, length), status_code=206, media_type=videos.MIME[kind], headers=headers
    )


@router.put(
    "/lessons/{lesson_id}/progress",
    response_model=ProgressOut,
    summary="Отметить урок пройденным или снять отметку (записанный студент)",
    responses=errors(401, 403, 404, 422),
)
def set_progress(lesson_id: int, data: ProgressIn, user: User, db: DB):
    return ProgressOut.model_validate(services.set_progress(db, user, lesson_id, data.completed), from_attributes=True)


@router.get(
    "/lessons/{lesson_id}/position",
    response_model=PositionOut,
    summary="Сохранённая позиция просмотра (фишка «Продолжить с того же места»)",
    responses=errors(401, 403, 404),
)
def get_position(lesson_id: int, user: User, db: DB):
    return PositionOut(lesson_id=lesson_id, position_seconds=services.get_position(db, user, lesson_id))


@router.put(
    "/lessons/{lesson_id}/position",
    response_model=PositionOut,
    summary="Сохранить позицию просмотра (от 0 до длительности урока)",
    responses=errors(401, 403, 404, 422),
)
def save_position(lesson_id: int, data: PositionIn, user: User, db: DB):
    seconds = services.save_position(db, user, lesson_id, data.position_seconds)
    return PositionOut(lesson_id=lesson_id, position_seconds=seconds)

