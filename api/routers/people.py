"""Студенты, записи и избранное."""

from fastapi import APIRouter, Response

import services
from deps import DB, Admin, Page, PageSize, User, errors
from schemas import (
    CourseOut,
    EnrollmentDetails,
    EnrollmentIn,
    EnrollmentOut,
    FavoriteOut,
    StudentIn,
    StudentOut,
)

router = APIRouter()


@router.post(
    "/enrollments",
    status_code=201,
    response_model=EnrollmentOut,
    tags=["enrollments"],
    summary="Записаться на курс (владелец - по токену; admin - любого студента)",
    responses=errors(401, 403, 404, 409, 422),
)
def enroll(data: EnrollmentIn, user: User, db: DB):
    return EnrollmentOut.model_validate(
        services.enroll(db, user, data.course_id, data.student_id), from_attributes=True
    )


@router.delete(
    "/enrollments/{enrollment_id}",
    status_code=204,
    tags=["enrollments"],
    summary="Отменить запись (владелец, admin)",
    responses=errors(401, 403, 404, 422),
)
def unenroll(enrollment_id: int, user: User, db: DB):
    services.unenroll(db, user, enrollment_id)
    return Response(status_code=204)


@router.get(
    "/enrollments",
    response_model=list[EnrollmentDetails],
    tags=["enrollments"],
    summary="Все записи (admin)",
    responses=errors(401, 403, 422),
)
def list_enrollments(user: Admin, db: DB, page: Page = 1, page_size: PageSize = 20):
    return services.list_enrollments(db, user, page, page_size)


@router.post(
    "/students",
    status_code=201,
    response_model=StudentOut,
    tags=["students"],
    summary="Создать профиль студента без учётной записи (admin)",
    responses=errors(401, 403, 409, 422),
)
def create_student(data: StudentIn, user: Admin, db: DB):
    return StudentOut.model_validate(services.create_student(db, user, data.name, data.email, data.age), from_attributes=True)


@router.get(
    "/students/{student_id}",
    response_model=StudentOut,
    tags=["students"],
    summary="Профиль студента (владелец, admin)",
    responses=errors(401, 403, 404, 422),
)
def get_student(student_id: int, user: User, db: DB):
    return StudentOut.model_validate(services.get_student(db, user, student_id), from_attributes=True)


@router.get(
    "/students/{student_id}/enrollments",
    response_model=list[EnrollmentDetails],
    tags=["students"],
    summary="Записи студента (владелец, admin)",
    responses=errors(401, 403, 404, 422),
)
def student_enrollments(student_id: int, user: User, db: DB):
    return services.student_enrollments(db, user, student_id)


# ---------- фишка «Избранное» ----------


@router.get(
    "/favorites",
    response_model=list[CourseOut],
    tags=["favorites"],
    summary="Моё избранное (только свой список)",
    responses=errors(401, 403),
)
def list_favorites(user: User, db: DB):
    return services.list_favorites(db, user)


@router.get(
    "/favorites/ids",
    response_model=list[str],
    tags=["favorites"],
    summary="id курсов в моём избранном - для отметок в каталоге",
    responses=errors(401, 403),
)
def favorite_ids(user: User, db: DB):
    return services.favorite_ids(db, user)


@router.put(
    "/favorites/{course_id}",
    response_model=FavoriteOut,
    tags=["favorites"],
    summary="Добавить курс в избранное (повтор ничего не меняет)",
    responses=errors(401, 403, 404),
)
def add_favorite(course_id: str, user: User, db: DB, response: Response):
    created = services.add_favorite(db, user, course_id)
    response.status_code = 201 if created else 200
    return FavoriteOut(course_id=course_id, favorite=True)


@router.delete(
    "/favorites/{course_id}",
    status_code=204,
    tags=["favorites"],
    summary="Убрать курс из избранного",
    responses=errors(401, 403, 404),
)
def remove_favorite(course_id: str, user: User, db: DB):
    services.remove_favorite(db, user, course_id)
    return Response(status_code=204)
