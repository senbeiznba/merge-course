"""GraphQL на Strawberry. Права - по таблице 5.1, правила - те же функции services.py.

Ошибки бизнес-правил (404, 409) приходят в userErrors с теми же кодами, что в REST;
отказ по правам - ошибка GraphQL с extensions.code. Неожиданные ошибки замаскированы.
"""

import logging
from collections import defaultdict
from datetime import datetime
from typing import Annotated, Any

import strawberry
from fastapi import Depends
from graphql import GraphQLError
from graphql.validation import NoSchemaIntrospectionCustomRule
from sqlalchemy import select
from sqlalchemy.orm import Session
from strawberry.dataloader import DataLoader
from strawberry.extensions import AddValidationRules, MaskErrors, MaxAliasesLimiter, QueryDepthLimiter
from strawberry.fastapi import BaseContext, GraphQLRouter
from strawberry.types import Info

import services
from config import settings
from db import get_db
from deps import optional_user
from errors import AccessDenied, NotAuthenticated, ServiceError
from models import Course as CourseModel
from models import Enrollment as EnrollmentModel
from models import Lesson as LessonModel
from models import Student as StudentModel
from security import CurrentUser

log = logging.getLogger("api.graphql")


def _rows_by(db: Session, column, keys: list, many: bool) -> list:
    model = column.class_
    rows = db.scalars(select(model).where(column.in_(keys))).all()
    groups: dict[Any, list] = defaultdict(list)
    for row in rows:
        groups[getattr(row, column.key)].append(row)
    if many:
        return [groups[k] for k in keys]
    return [groups[k][0] if groups[k] else None for k in keys]


class Context(BaseContext):
    """Создаётся на каждый запрос: сессия и загрузчики не переживают запрос."""

    def __init__(self, db: Session, user: CurrentUser | None):
        super().__init__()
        self.db = db
        self.user = user

        async def load_courses(keys: list[str]) -> list:
            return _rows_by(db, CourseModel.id, keys, many=False)

        async def load_students(keys: list[int]) -> list:
            return _rows_by(db, StudentModel.id, keys, many=False)

        async def load_course_enrollments(keys: list[str]) -> list:
            return _rows_by(db, EnrollmentModel.course_id, keys, many=True)

        async def load_student_enrollments(keys: list[int]) -> list:
            return _rows_by(db, EnrollmentModel.student_id, keys, many=True)

        async def load_course_stats(keys: list[str]) -> list:
            # число уроков, длительность и записанных - агрегатом, одним запросом (API-05)
            rows = db.execute(services.course_rows_stmt().where(CourseModel.id.in_(keys))).all()
            found = {c.id: (int(lc), int(d), int(e)) for c, lc, d, e in rows}
            return [found.get(k, (0, 0, 0)) for k in keys]

        async def load_lessons(keys: list[str]) -> list:
            rows = db.scalars(
                select(LessonModel)
                .where(LessonModel.course_id.in_(keys), LessonModel.video_key.is_not(None))
                .order_by(LessonModel.position, LessonModel.id)
            ).all()
            groups: dict[str, list] = defaultdict(list)
            for row in rows:
                groups[row.course_id].append(row)
            return [groups[k] for k in keys]

        async def load_progress(keys: list[tuple[int, str]]) -> list:
            by_student: dict[int, list[str]] = defaultdict(list)
            for sid, cid in keys:
                by_student[sid].append(cid)
            result: dict[tuple[int, str], services.Progress] = {}
            for sid, cids in by_student.items():  # один запрос на студента, не на курс
                for cid, prog in services.progress_for_courses(db, sid, cids).items():
                    result[(sid, cid)] = prog
            return [result[k] for k in keys]

        self.course = DataLoader(load_fn=load_courses)
        self.student = DataLoader(load_fn=load_students)
        self.enrollments_of_course = DataLoader(load_fn=load_course_enrollments)
        self.enrollments_of_student = DataLoader(load_fn=load_student_enrollments)
        self.course_stats = DataLoader(load_fn=load_course_stats)
        self.lessons = DataLoader(load_fn=load_lessons)
        self.progress = DataLoader(load_fn=load_progress)


def get_context(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[CurrentUser | None, Depends(optional_user)],
) -> Context:
    return Context(db, user)


def guard(fn, *args):
    """Отказ по правам -> ошибка GraphQL с кодом (а не пустой ответ)."""
    try:
        return fn(*args)
    except (NotAuthenticated, AccessDenied) as exc:
        raise GraphQLError(exc.message, extensions={"code": exc.code.upper()}) from None


def check_limit(limit: int) -> None:
    if not 1 <= limit <= 100:
        raise GraphQLError("limit должен быть от 1 до 100", extensions={"code": "BAD_USER_INPUT"})


Ctx = Info[Context, None]


@strawberry.type(name="Lesson")
class LessonType:
    id: strawberry.ID
    position: int
    title: str
    duration_seconds: int
    is_preview: bool


def lesson_out(m: LessonModel) -> LessonType:
    return LessonType(
        id=strawberry.ID(str(m.id)),
        position=m.position,
        title=m.title,
        duration_seconds=m.duration_seconds,
        is_preview=m.is_preview,
    )


@strawberry.type(name="Course")
class CourseType:
    id: strawberry.ID
    title: str
    description: str
    credits: int
    level: str
    is_elective: bool
    likes: int

    @strawberry.field(description="Число записанных - открыто всем")
    async def enrolled_count(self, info: Ctx) -> int:
        return (await info.context.course_stats.load(str(self.id)))[2]

    @strawberry.field(description="Число уроков с видео")
    async def lessons_count(self, info: Ctx) -> int:
        return (await info.context.course_stats.load(str(self.id)))[0]

    @strawberry.field(description="Сумма длительности уроков с видео")
    async def duration_seconds(self, info: Ctx) -> int:
        return (await info.context.course_stats.load(str(self.id)))[1]

    @strawberry.field(description="Уроки с видео, поля публичного списка")
    async def lessons(self, info: Ctx) -> list[LessonType]:
        return [lesson_out(m) for m in await info.context.lessons.load(str(self.id))]

    @strawberry.field(description="Список записавшихся (admin)")
    async def enrollments(self, info: Ctx) -> list["EnrollmentType"]:
        guard(services.require_admin, info.context.user)
        return [enrollment_out(e) for e in await info.context.enrollments_of_course.load(str(self.id))]


def course_out(m: CourseModel) -> CourseType:
    return CourseType(
        id=strawberry.ID(m.id),
        title=m.title,
        description=m.description,
        credits=m.credits,
        level=m.level,
        is_elective=m.is_elective,
        likes=m.likes,
    )


@strawberry.type(name="Progress")
class ProgressType:
    completed_lessons: int
    total_lessons: int
    percent: int
    next_lesson_id: strawberry.ID | None
    resume_lesson_id: strawberry.ID | None
    resume_position_seconds: int


@strawberry.type(name="Student")
class StudentType:
    id: strawberry.ID
    name: str
    _email: strawberry.Private[str]

    @strawberry.field(description="Только владелец и admin; при отказе - null и ошибка")
    def email(self, info: Ctx) -> str | None:
        guard(services.can_access_student, info.context.user, int(self.id))
        return self._email

    @strawberry.field(description="Записи студента (владелец, admin)")
    async def enrollments(self, info: Ctx) -> list["EnrollmentType"]:
        guard(services.can_access_student, info.context.user, int(self.id))
        return [enrollment_out(e) for e in await info.context.enrollments_of_student.load(int(self.id))]


def student_out(m: StudentModel) -> StudentType:
    return StudentType(id=strawberry.ID(str(m.id)), name=m.name, _email=m.email)


@strawberry.type(name="Enrollment")
class EnrollmentType:
    id: strawberry.ID
    enrolled_at: datetime | None
    course_id: strawberry.Private[str]
    student_id: strawberry.Private[int]

    @strawberry.field
    async def course(self, info: Ctx) -> CourseType | None:
        m = await info.context.course.load(self.course_id)
        return course_out(m) if m else None

    @strawberry.field
    async def student(self, info: Ctx) -> StudentType | None:
        m = await info.context.student.load(self.student_id)
        return student_out(m) if m else None

    @strawberry.field(description="Прогресс по урокам (владелец, admin); без N+1")
    async def progress(self, info: Ctx) -> ProgressType:
        guard(services.can_access_student, info.context.user, self.student_id)
        p = await info.context.progress.load((self.student_id, self.course_id))
        return ProgressType(
            completed_lessons=p.completed_lessons,
            total_lessons=p.total_lessons,
            percent=p.percent,
            next_lesson_id=strawberry.ID(str(p.next_lesson_id)) if p.next_lesson_id else None,
            resume_lesson_id=strawberry.ID(str(p.resume_lesson_id)) if p.resume_lesson_id else None,
            resume_position_seconds=p.resume_position_seconds,
        )


def enrollment_out(m: EnrollmentModel) -> EnrollmentType:
    return EnrollmentType(
        id=strawberry.ID(str(m.id)), enrolled_at=m.enrolled_at, course_id=m.course_id, student_id=m.student_id
    )


@strawberry.type(name="Me")
class MeType:
    id: strawberry.ID
    email: str
    role: str
    student_id: strawberry.Private[int | None]

    @strawberry.field(description="Профиль студента текущего пользователя (у admin может не быть)")
    async def student(self, info: Ctx) -> StudentType | None:
        if self.student_id is None:
            return None
        m = await info.context.student.load(self.student_id)
        return student_out(m) if m else None


@strawberry.type
class UserError:
    code: str
    message: str


@strawberry.input
class EnrollInput:
    course_id: strawberry.ID
    student_id: strawberry.ID | None = None


@strawberry.type
class EnrollPayload:
    enrollment: EnrollmentType | None = None
    user_errors: list[UserError] = strawberry.field(default_factory=list)


@strawberry.type
class LikePayload:
    course: CourseType | None = None
    user_errors: list[UserError] = strawberry.field(default_factory=list)


def as_user_errors(err: ServiceError) -> list[UserError]:
    return [UserError(code=err.code, message=err.message)]


@strawberry.type
class Query:
    @strawberry.field(description="Каталог (все)")
    def courses(
        self,
        info: Ctx,
        is_elective: bool | None = None,
        level: str | None = None,
        sort: str = "popular",
        limit: int = 20,
        offset: int = 0,
    ) -> list[CourseType]:
        check_limit(limit)
        stmt = select(CourseModel)
        if level is not None:
            if level not in services.COURSE_LEVELS:
                raise GraphQLError("Недопустимый level", extensions={"code": "BAD_USER_INPUT"})
            stmt = stmt.where(CourseModel.level == level)
        if is_elective is not None:
            stmt = stmt.where(CourseModel.is_elective == is_elective)
        if sort == "title":
            stmt = stmt.order_by(CourseModel.title, CourseModel.id)
        elif sort == "popular":
            stmt = stmt.order_by(CourseModel.likes.desc(), CourseModel.id)
        else:
            raise GraphQLError("Недопустимый sort", extensions={"code": "BAD_USER_INPUT"})
        rows = info.context.db.scalars(stmt.offset(max(0, offset)).limit(limit)).all()
        return [course_out(m) for m in rows]

    @strawberry.field(description="Курс (все)")
    def course(self, info: Ctx, id: strawberry.ID) -> CourseType | None:
        m = info.context.db.get(CourseModel, str(id))
        return course_out(m) if m else None

    @strawberry.field(description="Текущий пользователь (вошедший)")
    def me(self, info: Ctx) -> MeType:
        user = guard(services.require_user, info.context.user)
        return MeType(id=strawberry.ID(str(user.id)), email=user.email, role=user.role, student_id=user.student_id)

    @strawberry.field(description="Студенты (admin), limit 1-100")
    def students(self, info: Ctx, limit: int = 20, offset: int = 0) -> list[StudentType]:
        guard(services.require_admin, info.context.user)
        check_limit(limit)
        stmt = select(StudentModel).order_by(StudentModel.id).offset(max(0, offset)).limit(limit)
        return [student_out(m) for m in info.context.db.scalars(stmt)]

    @strawberry.field(description="Студент (владелец, admin); чужой - ошибка доступа")
    def student(self, info: Ctx, id: strawberry.ID) -> StudentType | None:
        try:
            sid = int(id)
        except ValueError:
            raise GraphQLError("Некорректный id", extensions={"code": "BAD_USER_INPUT"}) from None
        guard(services.can_access_student, info.context.user, sid)
        m = info.context.db.get(StudentModel, sid)
        return student_out(m) if m else None

    @strawberry.field(description="Все записи (admin), limit 1-100")
    def enrollments(self, info: Ctx, limit: int = 20, offset: int = 0) -> list[EnrollmentType]:
        guard(services.require_admin, info.context.user)
        check_limit(limit)
        stmt = select(EnrollmentModel).order_by(EnrollmentModel.id).offset(max(0, offset)).limit(limit)
        return [enrollment_out(m) for m in info.context.db.scalars(stmt)]


@strawberry.type
class Mutation:
    @strawberry.mutation(description="Запись на курс: то же правило, что REST POST /enrollments")
    def enroll(self, info: Ctx, input: EnrollInput) -> EnrollPayload:
        try:
            sid = int(input.student_id) if input.student_id is not None else None
        except ValueError:
            return EnrollPayload(user_errors=[UserError(code="validation-error", message="Некорректный studentId")])
        try:
            enrollment = guard(services.enroll, info.context.db, info.context.user, str(input.course_id), sid)
        except GraphQLError:
            raise
        except ServiceError as err:
            return EnrollPayload(user_errors=as_user_errors(err))
        return EnrollPayload(enrollment=enrollment_out(enrollment))

    @strawberry.mutation(description="Лайк курса (вошедший)")
    def like_course(self, info: Ctx, id: strawberry.ID) -> LikePayload:
        try:
            guard(services.like_course, info.context.db, info.context.user, str(id))
        except GraphQLError:
            raise
        except ServiceError as err:
            return LikePayload(user_errors=as_user_errors(err))
        m = info.context.db.get(CourseModel, str(id))
        return LikePayload(course=course_out(m) if m else None)


def _should_mask(error: GraphQLError) -> bool:
    original = error.original_error
    return original is not None and not isinstance(original, GraphQLError | ServiceError)


extensions: list = [
    QueryDepthLimiter(max_depth=5),
    MaxAliasesLimiter(max_alias_count=10),
    MaskErrors(should_mask_error=_should_mask, error_message="Внутренняя ошибка"),
]
if not settings.introspection_enabled:
    extensions.append(AddValidationRules([NoSchemaIntrospectionCustomRule]))

class Schema(strawberry.Schema):
    def process_errors(self, errors, execution_context=None) -> None:
        # отказы по правам и ошибки ввода - ожидаемые: в журнал без трассировки (SEC-12)
        unexpected = [e for e in errors if _should_mask(e)]
        for e in errors:
            if not _should_mask(e):
                log.info("graphql error: %s", (e.extensions or {}).get("code", "GRAPHQL_ERROR"))
        if unexpected:
            super().process_errors(unexpected, execution_context)


schema = Schema(query=Query, mutation=Mutation, extensions=extensions)


def make_router() -> GraphQLRouter:
    return GraphQLRouter(
        schema,
        context_getter=get_context,
        graphql_ide="graphiql" if not settings.is_production else None,
    )
