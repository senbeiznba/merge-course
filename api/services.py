"""Правила приложения (API-04).

REST и GraphQL вызывают одни и те же функции. Сервис ничего не знает про HTTP: он
получает сессию БД и текущего пользователя (CurrentUser) и поднимает ServiceError.
События реального времени публикуются только после успешной фиксации транзакции.
"""

import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Select, and_, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import realtime
import videos
from errors import AccessDenied, NotAuthenticated, RateLimited, ServiceError, invalid
from models import (
    Course,
    Enrollment,
    Favorite,
    Lesson,
    LessonPosition,
    LessonProgress,
    Student,
    User,
)
from security import (
    CurrentUser,
    create_access_token,
    hash_password,
    login_failures,
    verify_password,
)

log = logging.getLogger("api.services")

PASSWORD_MIN = 15
PASSWORD_MAX = 128

# Имя ограничения -> ошибка предметной области. Имена задаёт naming_convention в db.py.
CONSTRAINT_ERRORS: dict[str, tuple[str, str]] = {
    "students_email_key": ("email-taken", "Этот e-mail уже зарегистрирован"),
    "users_email_key": ("email-taken", "Этот e-mail уже зарегистрирован"),
    "enrollments_course_id_student_id_key": ("already-enrolled", "Студент уже записан на этот курс"),
    "enrollments_course_id_fkey": ("course-not-found", "Курс не найден"),
    "enrollments_student_id_fkey": ("student-not-found", "Студент не найден"),
    "courses_pkey": ("course-id-taken", "Курс с таким id уже существует"),
    "lessons_course_id_fkey": ("course-not-found", "Курс не найден"),
    "favorites_course_id_fkey": ("course-not-found", "Курс не найден"),
}


def commit(db: Session, overrides: dict[str, tuple[str, str]] | None = None) -> None:
    """Зафиксировать транзакцию, переведя нарушение ограничения в ServiceError."""
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        diag = getattr(exc.orig, "diag", None)
        name = getattr(diag, "constraint_name", None)
        mapping = {**CONSTRAINT_ERRORS, **(overrides or {})}
        if name in mapping:
            code, message = mapping[name]
            raise ServiceError(code, message) from exc
        if name and name.endswith("_check"):
            raise ServiceError(
                "validation-error",
                "Данные нарушают ограничение базы",
                errors=[{"field": name, "message": "значение вне допустимого диапазона"}],
            ) from exc
        raise


def normalize_email(email: str) -> str:
    return email.strip().lower()


def require_user(actor: CurrentUser | None) -> CurrentUser:
    if actor is None:
        raise NotAuthenticated()
    return actor


def require_admin(actor: CurrentUser | None) -> CurrentUser:
    actor = require_user(actor)
    if not actor.is_admin:
        raise AccessDenied("Действие доступно только администратору")
    return actor


def can_access_student(actor: CurrentUser | None, student_id: int) -> None:
    """Владелец или admin. Владельца определяет токен, а не id из запроса (SEC-01).

    Для чужого объекта всегда 403 - и когда он есть, и когда его нет: так ответ не
    раскрывает, существует ли чужая запись (docs/ARCHITECTURE.md, решение 1).
    """
    actor = require_user(actor)
    if actor.is_admin:
        return
    if actor.student_id is None or actor.student_id != student_id:
        raise AccessDenied("Это данные другого студента")


def require_student(actor: CurrentUser | None) -> int:
    actor = require_user(actor)
    if actor.student_id is None:
        raise AccessDenied("Действие доступно только студенту")
    return actor.student_id


# =====================================================================
# Регистрация и вход (FR-03, FR-04, SEC-02, SEC-03)
# =====================================================================


def validate_password(password: str) -> None:
    if not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
        raise invalid("password", f"Пароль должен быть от {PASSWORD_MIN} до {PASSWORD_MAX} знаков")


def register(db: Session, email: str, name: str, password: str) -> tuple[User, str, int]:
    email = normalize_email(email)
    name = name.strip()
    if len(name) < 2:
        raise invalid("name", "Имя должно быть не короче 2 знаков")
    validate_password(password)
    # Профиль и пользователь создаются одной транзакцией: при отказе не остаётся сироты.
    student = Student(name=name, email=email)
    db.add(student)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise ServiceError("email-taken", "Этот e-mail уже зарегистрирован") from None
    user = User(email=email, password_hash=hash_password(password), role="student", student_id=student.id)
    db.add(user)
    commit(db)
    token, expires_in = create_access_token(user.id, user.role, user.student_id, user.email)
    return user, token, expires_in


def login(db: Session, email: str, password: str) -> tuple[User, str, int]:
    key = normalize_email(email)
    retry = login_failures.retry_after(key)
    if retry is not None:
        log.warning("login blocked (rate limit) email=%s", key)
        raise RateLimited(retry, "Слишком много неудачных попыток входа, попробуйте позже")
    user = db.scalar(select(User).where(User.email == key))
    # verify выполняется всегда, даже если пользователя нет (DUMMY_HASH): одинаковое время
    ok = verify_password(password, user.password_hash if user else None)
    if not ok or user is None:
        login_failures.hit(key)
        log.warning("login failed email=%s", key)
        raise ServiceError("invalid-credentials", "Неверный e-mail или пароль")
    login_failures.reset(key)
    token, expires_in = create_access_token(user.id, user.role, user.student_id, user.email)
    return user, token, expires_in


def get_me(db: Session, actor: CurrentUser | None) -> tuple[User, Student | None]:
    actor = require_user(actor)
    user = db.get(User, actor.id)
    if user is None:
        raise NotAuthenticated("Учётная запись не найдена")
    student = db.get(Student, user.student_id) if user.student_id else None
    return user, student


# =====================================================================
# Курсы (FR-01, FR-02, FR-07)
# =====================================================================

COURSE_SORTS = {"popular", "title"}
COURSE_LEVELS = {"beginner", "intermediate", "advanced"}


def _lessons_agg():
    return (
        select(
            Lesson.course_id.label("course_id"),
            func.count(Lesson.id).label("lessons_count"),
            func.coalesce(func.sum(Lesson.duration_seconds), 0).label("duration_seconds"),
        )
        .where(Lesson.video_key.is_not(None))
        .group_by(Lesson.course_id)
        .subquery("lesson_agg")
    )


def _enroll_agg():
    return (
        select(Enrollment.course_id.label("course_id"), func.count(Enrollment.id).label("enrolled"))
        .group_by(Enrollment.course_id)
        .subquery("enroll_agg")
    )


def course_rows_stmt() -> Select:
    """Курсы вместе с числом уроков, длительностью и числом записанных - одним запросом (API-05)."""
    la = _lessons_agg()
    ea = _enroll_agg()
    return (
        select(
            Course,
            func.coalesce(la.c.lessons_count, 0).label("lessons_count"),
            func.coalesce(la.c.duration_seconds, 0).label("duration_seconds"),
            func.coalesce(ea.c.enrolled, 0).label("enrolled"),
        )
        .outerjoin(la, la.c.course_id == Course.id)
        .outerjoin(ea, ea.c.course_id == Course.id)
    )


def course_dict(course: Course, lessons_count: int = 0, duration: int = 0, enrolled: int = 0) -> dict[str, Any]:
    return {
        "id": course.id,
        "title": course.title,
        "description": course.description,
        "credits": course.credits,
        "level": course.level,
        "is_elective": course.is_elective,
        "likes": course.likes,
        "enrolled_count": int(enrolled),
        "lessons_count": int(lessons_count),
        "duration_seconds": int(duration),
    }


def list_courses(
    db: Session,
    *,
    is_elective: bool | None,
    level: str | None,
    sort: str,
    page: int,
    page_size: int,
) -> tuple[list[dict[str, Any]], int]:
    # значения sort и level - только из белого списка (SEC-04); остальное отсекает схема (422)
    if sort not in COURSE_SORTS:
        raise invalid("sort", "Допустимо: popular, title")
    if level is not None and level not in COURSE_LEVELS:
        raise invalid("level", "Допустимо: beginner, intermediate, advanced")
    filters = []
    if is_elective is not None:
        filters.append(Course.is_elective == is_elective)
    if level is not None:
        filters.append(Course.level == level)

    total = db.scalar(select(func.count(Course.id)).where(*filters)) or 0
    stmt = course_rows_stmt().where(*filters)
    if sort == "title":
        stmt = stmt.order_by(Course.title, Course.id)
    else:
        stmt = stmt.order_by(Course.likes.desc(), Course.id)
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    rows = db.execute(stmt).all()
    return [course_dict(c, lc, d, e) for c, lc, d, e in rows], total


def get_course(db: Session, course_id: str) -> dict[str, Any]:
    row = db.execute(course_rows_stmt().where(Course.id == course_id)).first()
    if row is None:
        raise ServiceError("course-not-found", "Курс не найден")
    return course_dict(*row)


def _enrolled_count(db: Session, course_id: str) -> int:
    return db.scalar(select(func.count(Enrollment.id)).where(Enrollment.course_id == course_id)) or 0


def _refresh_embedding(db: Session, course: Course) -> None:
    """Эмбеддинг курса пересчитывается после сохранения; сбой не отменяет сохранение (AI-05)."""
    import ai  # локальный импорт: ai зависит от services

    try:
        ai.update_course_embedding(db, course)
    except Exception:
        db.rollback()
        log.warning("embedding update failed for course=%s", course.id)


def create_course(db: Session, actor: CurrentUser | None, data: dict[str, Any]) -> dict[str, Any]:
    require_admin(actor)
    course = Course(**data, likes=0)
    db.add(course)
    commit(db)
    _refresh_embedding(db, course)
    return get_course(db, course.id)


def update_course(db: Session, actor: CurrentUser | None, course_id: str, data: dict[str, Any]) -> dict[str, Any]:
    require_admin(actor)
    course = db.get(Course, course_id)
    if course is None:
        raise ServiceError("course-not-found", "Курс не найден")
    for key, value in data.items():
        setattr(course, key, value)
    commit(db)
    _refresh_embedding(db, course)
    realtime.publish("course.updated", courseId=course_id)
    return get_course(db, course_id)


def delete_course(db: Session, actor: CurrentUser | None, course_id: str) -> None:
    require_admin(actor)
    course = db.get(Course, course_id)
    if course is None:
        raise ServiceError("course-not-found", "Курс не найден")
    keys = list(db.scalars(select(Lesson.video_key).where(Lesson.course_id == course_id, Lesson.video_key.is_not(None))))
    db.delete(course)
    # тот же внешний ключ, что при записи на несуществующий курс, но здесь ответ другой
    commit(db, {"enrollments_course_id_fkey": ("course-has-enrollments", "На курс есть записи, удалить нельзя")})
    for key in keys:
        videos.delete_quietly(key)
    realtime.publish("course.deleted", courseId=course_id)


def like_course(db: Session, actor: CurrentUser | None, course_id: str) -> dict[str, Any]:
    require_user(actor)
    likes = db.scalar(
        update(Course).where(Course.id == course_id).values(likes=Course.likes + 1).returning(Course.likes)
    )
    if likes is None:
        db.rollback()
        raise ServiceError("course-not-found", "Курс не найден")
    commit(db)
    realtime.publish("course.liked", courseId=course_id, likes=likes)
    return get_course(db, course_id)


def course_stats(db: Session) -> dict[str, int]:
    row = db.execute(
        select(
            select(func.count(Course.id)).scalar_subquery(),
            select(func.count(Student.id)).scalar_subquery(),
            select(func.count(Enrollment.id)).scalar_subquery(),
            select(func.coalesce(func.sum(Course.likes), 0)).scalar_subquery(),
            select(func.count(Lesson.id)).where(Lesson.video_key.is_not(None)).scalar_subquery(),
        )
    ).one()
    return {
        "courses": int(row[0]),
        "students": int(row[1]),
        "enrollments": int(row[2]),
        "likes": int(row[3]),
        "lessons": int(row[4]),
    }


# =====================================================================
# Студенты и записи (FR-05, FR-06)
# =====================================================================


def create_student(db: Session, actor: CurrentUser | None, name: str, email: str, age: int | None) -> Student:
    require_admin(actor)
    name = name.strip()
    if len(name) < 2:
        raise invalid("name", "Имя должно быть не короче 2 знаков")
    student = Student(name=name, email=normalize_email(email), age=age)
    db.add(student)
    commit(db)
    return student


def get_student(db: Session, actor: CurrentUser | None, student_id: int) -> Student:
    can_access_student(actor, student_id)
    student = db.get(Student, student_id)
    if student is None:
        raise ServiceError("student-not-found", "Студент не найден")
    return student


def enrollment_rows_stmt() -> Select:
    return (
        select(
            Enrollment.id,
            Enrollment.course_id,
            Enrollment.student_id,
            Enrollment.enrolled_at,
            Course.title.label("course_title"),
            Student.name.label("student_name"),
        )
        .join(Course, Course.id == Enrollment.course_id)
        .join(Student, Student.id == Enrollment.student_id)
        .order_by(Enrollment.id)
    )


def list_enrollments(db: Session, actor: CurrentUser | None, page: int, page_size: int) -> list[dict[str, Any]]:
    require_admin(actor)
    rows = db.execute(enrollment_rows_stmt().offset((page - 1) * page_size).limit(page_size)).mappings()
    return [dict(r) for r in rows]


def student_enrollments(db: Session, actor: CurrentUser | None, student_id: int) -> list[dict[str, Any]]:
    can_access_student(actor, student_id)
    if db.get(Student, student_id) is None:
        raise ServiceError("student-not-found", "Студент не найден")
    rows = db.execute(enrollment_rows_stmt().where(Enrollment.student_id == student_id)).mappings()
    return [dict(r) for r in rows]


def enroll(db: Session, actor: CurrentUser | None, course_id: str, student_id: int | None) -> Enrollment:
    actor = require_user(actor)
    sid = student_id if student_id is not None else actor.student_id
    if sid is None:
        raise invalid("studentId", "Укажите studentId")
    can_access_student(actor, sid)
    enrollment = Enrollment(course_id=course_id, student_id=sid)
    db.add(enrollment)
    commit(db)
    realtime.publish("enrollment.created", courseId=course_id, enrolled=_enrolled_count(db, course_id))
    return enrollment


def unenroll(db: Session, actor: CurrentUser | None, enrollment_id: int) -> None:
    actor = require_user(actor)
    enrollment = db.get(Enrollment, enrollment_id)
    if enrollment is None:
        raise ServiceError("enrollment-not-found", "Запись не найдена")
    can_access_student(actor, enrollment.student_id)
    course_id = enrollment.course_id
    db.delete(enrollment)  # прогресс не стирается (VID-05)
    commit(db)
    realtime.publish("enrollment.deleted", courseId=course_id, enrolled=_enrolled_count(db, course_id))


def is_enrolled(db: Session, student_id: int | None, course_id: str) -> bool:
    if student_id is None:
        return False
    return (
        db.scalar(
            select(Enrollment.id).where(Enrollment.student_id == student_id, Enrollment.course_id == course_id)
        )
        is not None
    )


def my_enrollment(db: Session, actor: CurrentUser | None, course_id: str) -> Enrollment | None:
    actor = require_user(actor)
    if actor.student_id is None:
        return None
    return db.scalar(
        select(Enrollment).where(Enrollment.student_id == actor.student_id, Enrollment.course_id == course_id)
    )


# =====================================================================
# Уроки и видео (VID-01..VID-05)
# =====================================================================


def _course_or_404(db: Session, course_id: str) -> Course:
    course = db.get(Course, course_id)
    if course is None:
        raise ServiceError("course-not-found", "Курс не найден")
    return course


def _lesson_visible(db: Session, actor: CurrentUser | None, lesson_id: int) -> Lesson:
    """Урок без видео - черновик: для всех, кроме admin, его нет (404)."""
    lesson = db.get(Lesson, lesson_id)
    if lesson is None or (not lesson.has_video and not (actor and actor.is_admin)):
        raise ServiceError("lesson-not-found", "Урок не найден")
    return lesson


def list_lessons(db: Session, actor: CurrentUser | None, course_id: str) -> list[Lesson]:
    _course_or_404(db, course_id)
    stmt = select(Lesson).where(Lesson.course_id == course_id).order_by(Lesson.position, Lesson.id)
    if not (actor and actor.is_admin):
        stmt = stmt.where(Lesson.video_key.is_not(None))
    return list(db.scalars(stmt))


def create_lesson(db: Session, actor: CurrentUser | None, course_id: str, data: dict[str, Any]) -> Lesson:
    require_admin(actor)
    _course_or_404(db, course_id)
    if data.get("position") is None:
        last = db.scalar(select(func.max(Lesson.position)).where(Lesson.course_id == course_id))
        data["position"] = (last or 0) + 1
    lesson = Lesson(course_id=course_id, **data)
    db.add(lesson)
    commit(db)
    return lesson


def update_lesson(db: Session, actor: CurrentUser | None, lesson_id: int, data: dict[str, Any]) -> Lesson:
    require_admin(actor)
    lesson = db.get(Lesson, lesson_id)
    if lesson is None:
        raise ServiceError("lesson-not-found", "Урок не найден")
    for key, value in data.items():
        setattr(lesson, key, value)
    commit(db)
    return lesson


def delete_lesson(db: Session, actor: CurrentUser | None, lesson_id: int) -> None:
    require_admin(actor)
    lesson = db.get(Lesson, lesson_id)
    if lesson is None:
        raise ServiceError("lesson-not-found", "Урок не найден")
    key = lesson.video_key
    db.delete(lesson)  # отметки прогресса удаляет ON DELETE CASCADE
    commit(db)
    videos.delete_quietly(key)


def check_lesson_upload(db: Session, actor: CurrentUser | None, lesson_id: int) -> None:
    """Права и существование урока проверяются ДО чтения тела запроса (SEC-14)."""
    require_admin(actor)
    if db.get(Lesson, lesson_id) is None:
        raise ServiceError("lesson-not-found", "Урок не найден")


def attach_video(db: Session, lesson_id: int, key: str, kind: str, size: int) -> Lesson:
    """Сохранить новый файл в уроке. Старый файл удаляется только после фиксации."""
    try:
        lesson = db.get(Lesson, lesson_id)
        if lesson is None:
            raise ServiceError("lesson-not-found", "Урок не найден")
        old_key = lesson.video_key
        lesson.video_key, lesson.video_type, lesson.video_size = key, kind, size
        commit(db)
    except BaseException:
        videos.delete_quietly(key)  # запись в БД не удалась - файл-сирота не остаётся
        raise
    if old_key and old_key != key:
        videos.delete_quietly(old_key)
    return lesson


def can_view_lesson(db: Session, actor: CurrentUser | None, lesson: Lesson) -> None:
    """Подробности и видео: admin, записанный студент, а превью - любой вошедший."""
    actor = require_user(actor)
    if actor.is_admin or lesson.is_preview:
        return
    if not is_enrolled(db, actor.student_id, lesson.course_id):
        raise AccessDenied("Урок доступен только записанным на курс")


def get_lesson(db: Session, actor: CurrentUser | None, lesson_id: int) -> Lesson:
    require_user(actor)
    lesson = _lesson_visible(db, actor, lesson_id)
    can_view_lesson(db, actor, lesson)
    return lesson


def video_for_download(db: Session, actor: CurrentUser | None, lesson_id: int) -> tuple[Any, str, int]:
    lesson = get_lesson(db, actor, lesson_id)
    if not lesson.video_key or not lesson.video_type:
        raise ServiceError("video-not-found", "У урока нет видео")
    path = videos.path_for(lesson.video_key)
    if not path.is_file():
        log.error("video file missing on disk for lesson=%s", lesson_id)
        raise ServiceError("video-not-found", "Файл видео не найден")
    return path, lesson.video_type, path.stat().st_size


# ---------- прогресс ----------


@dataclass
class Progress:
    completed_lesson_ids: list[int] = field(default_factory=list)
    completed_lessons: int = 0
    total_lessons: int = 0
    percent: int = 0
    next_lesson_id: int | None = None
    resume_lesson_id: int | None = None
    resume_position_seconds: int = 0


def _progress_rows_stmt(student_id: int, course_ids: Iterable[str]) -> Select:
    """Уроки с видео + отметки и позиции студента - один запрос на любое число курсов."""
    return (
        select(
            Lesson.course_id,
            Lesson.id,
            LessonProgress.lesson_id.is_not(None).label("done"),
            LessonPosition.position_seconds,
            LessonPosition.updated_at,
        )
        .outerjoin(
            LessonProgress,
            and_(LessonProgress.lesson_id == Lesson.id, LessonProgress.student_id == student_id),
        )
        .outerjoin(
            LessonPosition,
            and_(LessonPosition.lesson_id == Lesson.id, LessonPosition.student_id == student_id),
        )
        .where(Lesson.course_id.in_(list(course_ids)), Lesson.video_key.is_not(None))
        .order_by(Lesson.course_id, Lesson.position, Lesson.id)
    )


def _build_progress(rows: list[Any]) -> Progress:
    p = Progress(total_lessons=len(rows))
    latest = None
    for _, lesson_id, done, pos, updated in rows:
        if done:
            p.completed_lesson_ids.append(lesson_id)
        elif p.next_lesson_id is None:
            p.next_lesson_id = lesson_id
        if pos is not None and (latest is None or updated > latest):
            latest = updated
            p.resume_lesson_id, p.resume_position_seconds = lesson_id, pos
    p.completed_lessons = len(p.completed_lesson_ids)
    p.percent = round(100 * p.completed_lessons / p.total_lessons) if p.total_lessons else 0
    if p.resume_lesson_id is None:
        p.resume_lesson_id = p.next_lesson_id
    return p


def progress_for_courses(db: Session, student_id: int, course_ids: list[str]) -> dict[str, Progress]:
    grouped: dict[str, list[Any]] = {cid: [] for cid in course_ids}
    if course_ids:
        for row in db.execute(_progress_rows_stmt(student_id, course_ids)):
            grouped.setdefault(row[0], []).append(row)
    return {cid: _build_progress(rows) for cid, rows in grouped.items()}


def course_progress(db: Session, actor: CurrentUser | None, course_id: str) -> Progress:
    actor = require_user(actor)
    _course_or_404(db, course_id)
    total = (
        db.scalar(
            select(func.count(Lesson.id)).where(Lesson.course_id == course_id, Lesson.video_key.is_not(None))
        )
        or 0
    )
    if not is_enrolled(db, actor.student_id, course_id):
        return Progress(total_lessons=total)  # у не записанного - нули
    assert actor.student_id is not None
    return progress_for_courses(db, actor.student_id, [course_id])[course_id]


def _require_enrolled_student(db: Session, actor: CurrentUser | None, lesson: Lesson) -> int:
    actor = require_user(actor)
    if actor.is_admin or actor.student_id is None:
        raise AccessDenied("Отметки ставит только записанный студент")
    if not is_enrolled(db, actor.student_id, lesson.course_id):
        raise AccessDenied("Отметки ставит только записанный студент")
    return actor.student_id


def set_progress(db: Session, actor: CurrentUser | None, lesson_id: int, completed: bool) -> Progress:
    require_user(actor)
    lesson = _lesson_visible(db, actor, lesson_id)
    student_id = _require_enrolled_student(db, actor, lesson)
    if completed:
        db.execute(
            pg_insert(LessonProgress)
            .values(student_id=student_id, lesson_id=lesson_id)
            .on_conflict_do_nothing(index_elements=["student_id", "lesson_id"])
        )
    else:
        db.execute(
            delete(LessonProgress).where(
                LessonProgress.student_id == student_id, LessonProgress.lesson_id == lesson_id
            )
        )
    commit(db)
    return progress_for_courses(db, student_id, [lesson.course_id])[lesson.course_id]


# =====================================================================
# Фишка «Продолжить с того же места»
# =====================================================================


def _viewer_student(db: Session, actor: CurrentUser | None, lesson_id: int) -> tuple[Lesson, int]:
    """Позицию хранит студент, которому урок доступен (записан или превью)."""
    actor = require_user(actor)
    lesson = _lesson_visible(db, actor, lesson_id)
    if actor.is_admin or actor.student_id is None:
        raise AccessDenied("Позиция просмотра хранится только для студентов")
    can_view_lesson(db, actor, lesson)
    return lesson, actor.student_id


def save_position(db: Session, actor: CurrentUser | None, lesson_id: int, seconds: int) -> int:
    lesson, student_id = _viewer_student(db, actor, lesson_id)
    if seconds < 0 or seconds > lesson.duration_seconds:
        raise invalid("positionSeconds", f"Позиция должна быть от 0 до {lesson.duration_seconds} секунд")
    stmt = pg_insert(LessonPosition).values(student_id=student_id, lesson_id=lesson_id, position_seconds=seconds)
    db.execute(
        stmt.on_conflict_do_update(
            index_elements=["student_id", "lesson_id"],
            set_={"position_seconds": seconds, "updated_at": func.now()},
        )
    )
    commit(db)
    return seconds


def get_position(db: Session, actor: CurrentUser | None, lesson_id: int) -> int:
    _, student_id = _viewer_student(db, actor, lesson_id)
    pos = db.scalar(
        select(LessonPosition.position_seconds).where(
            LessonPosition.student_id == student_id, LessonPosition.lesson_id == lesson_id
        )
    )
    return int(pos or 0)


# =====================================================================
# Фишка «Избранное»
# =====================================================================


def list_favorites(db: Session, actor: CurrentUser | None) -> list[dict[str, Any]]:
    student_id = require_student(actor)
    stmt = (
        course_rows_stmt()
        .join(Favorite, and_(Favorite.course_id == Course.id, Favorite.student_id == student_id))
        .order_by(Favorite.created_at.desc(), Course.id)
    )
    return [course_dict(c, lc, d, e) for c, lc, d, e in db.execute(stmt).all()]


def favorite_ids(db: Session, actor: CurrentUser | None) -> list[str]:
    student_id = require_student(actor)
    return list(
        db.scalars(select(Favorite.course_id).where(Favorite.student_id == student_id).order_by(Favorite.course_id))
    )


def add_favorite(db: Session, actor: CurrentUser | None, course_id: str) -> bool:
    student_id = require_student(actor)
    _course_or_404(db, course_id)
    created = db.scalar(
        pg_insert(Favorite)
        .values(student_id=student_id, course_id=course_id)
        .on_conflict_do_nothing(index_elements=["student_id", "course_id"])
        .returning(Favorite.course_id)
    )
    commit(db)
    return created is not None


def remove_favorite(db: Session, actor: CurrentUser | None, course_id: str) -> None:
    student_id = require_student(actor)
    _course_or_404(db, course_id)
    db.execute(delete(Favorite).where(Favorite.student_id == student_id, Favorite.course_id == course_id))
    commit(db)

