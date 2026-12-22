from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response

import ai
import services
from deps import DB, Admin, OptionalUser, Page, PageSize, User, errors
from schemas import (
    CourseIn,
    CourseOut,
    CourseUpdate,
    LessonAdmin,
    LessonIn,
    LessonOut,
    LessonPublic,
    ProgressOut,
    SimilarCourse,
    StatsOut,
)

router = APIRouter(tags=["courses"])


@router.get(
    "/courses",
    response_model=list[CourseOut],
    summary="Каталог: фильтр, сортировка, страницы; общее число - в X-Total-Count",
    responses=errors(422),
)
def list_courses(
    response: Response,
    db: DB,
    page: Page = 1,
    page_size: PageSize = 20,
    is_elective: bool | None = None,
    level: Literal["beginner", "intermediate", "advanced"] | None = None,
    sort: Literal["popular", "title"] = "popular",
):
    items, total = services.list_courses(
        db, is_elective=is_elective, level=level, sort=sort, page=page, page_size=page_size
    )
    response.headers["X-Total-Count"] = str(total)
    return items


@router.get("/courses/{course_id}", response_model=CourseOut, summary="Курс", responses=errors(404, 422))
def get_course(course_id: str, db: DB):
    return services.get_course(db, course_id)


@router.post(
    "/courses/{course_id}/like", response_model=CourseOut, summary="Лайк курса", responses=errors(401, 404)
)
def like_course(course_id: str, user: User, db: DB):
    return services.like_course(db, user, course_id)


@router.post(
    "/courses",
    status_code=201,
    response_model=CourseOut,
    summary="Создать курс (admin)",
    responses=errors(401, 403, 409, 422),
)
def create_course(data: CourseIn, user: Admin, db: DB):
    return services.create_course(db, user, data.model_dump())


@router.put(
    "/courses/{course_id}",
    response_model=CourseOut,
    summary="Изменить курс (admin); id не меняется",
    responses=errors(401, 403, 404, 422),
)
def update_course(course_id: str, data: CourseUpdate, user: Admin, db: DB):
    return services.update_course(db, user, course_id, data.model_dump())


@router.delete(
    "/courses/{course_id}",
    status_code=204,
    summary="Удалить курс без записей вместе с уроками и видео (admin)",
    responses=errors(401, 403, 404, 409),
)
def delete_course(course_id: str, user: Admin, db: DB):
    services.delete_course(db, user, course_id)
    return Response(status_code=204)


@router.get(
    "/courses/{course_id}/lessons",
    response_model=list[LessonAdmin | LessonPublic],
    summary="Уроки курса: гостю и студенту - только с видео и публичные поля; admin - все",
    responses=errors(404),
)
def list_lessons(course_id: str, user: OptionalUser, db: DB):
    lessons = services.list_lessons(db, user, course_id)
    if user and user.is_admin:
        return [
            LessonAdmin(
                id=x.id,
                position=x.position,
                title=x.title,
                duration_seconds=x.duration_seconds,
                is_preview=x.is_preview,
                description=x.description,
                has_video=x.has_video,
                video_type=x.video_type,
                video_size=x.video_size,
            )
            for x in lessons
        ]
    return [
        LessonPublic(
            id=x.id, position=x.position, title=x.title, duration_seconds=x.duration_seconds, is_preview=x.is_preview
        )
        for x in lessons
    ]


@router.post(
    "/courses/{course_id}/lessons",
    status_code=201,
    response_model=LessonOut,
    summary="Создать урок-черновик (admin); видео загружается отдельно",
    responses=errors(401, 403, 404, 422),
)
def create_lesson(course_id: str, data: LessonIn, user: Admin, db: DB):
    lesson = services.create_lesson(db, user, course_id, data.model_dump())
    return LessonOut.model_validate(lesson, from_attributes=True)


@router.get(
    "/courses/{course_id}/progress",
    response_model=ProgressOut,
    summary="Прогресс текущего пользователя по курсу",
    responses=errors(401, 404),
)
def course_progress(course_id: str, user: User, db: DB):
    return ProgressOut.model_validate(services.course_progress(db, user, course_id), from_attributes=True)


@router.get(
    "/courses/{course_id}/similar",
    response_model=list[SimilarCourse],
    summary="Похожие курсы по близости эмбеддингов (фишка)",
    responses=errors(404, 422),
)
def similar_courses(course_id: str, db: DB, limit: Annotated[int, Query(ge=1, le=10)] = 4):
    return ai.similar(db, course_id, limit)


@router.get("/stats/courses", response_model=StatsOut, summary="Сводные счётчики каталога")
def stats(db: DB):
    return services.course_stats(db)
