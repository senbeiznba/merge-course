"""Схемы запросов и ответов REST. Поля JSON - в camelCase."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from pydantic.alias_generators import to_camel

SLUG = r"^[a-z0-9]+(-[a-z0-9]+)*$"
Level = Literal["beginner", "intermediate", "advanced"]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=120)]
Description = Annotated[str, StringConstraints(max_length=2000)]
# Простая проверка формата: подтверждение e-mail вне рамок работы (раздел 2)
Email = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
]


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, validate_by_name=True, validate_by_alias=True)


class StrictIn(CamelModel):
    """Входные данные: лишнее поле - 422 (например, likes в курсе, FR-07)."""

    model_config = ConfigDict(
        alias_generator=to_camel, validate_by_name=True, validate_by_alias=True, extra="forbid"
    )


# ---------- Problem Details ----------


class FieldError(BaseModel):
    field: str
    message: str


class Problem(BaseModel):
    type: str
    title: str
    status: int
    detail: str | None = None
    instance: str | None = None
    errors: list[FieldError] | None = None


# ---------- auth ----------


class RegisterIn(StrictIn):
    email: Email
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    password: Annotated[str, StringConstraints(min_length=15, max_length=128)]


class LoginIn(StrictIn):
    email: Annotated[str, StringConstraints(min_length=1, max_length=254)]
    password: Annotated[str, StringConstraints(min_length=1, max_length=1024)]


class TokenOut(CamelModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    role: str


class MeOut(CamelModel):
    id: int
    email: str
    role: str
    student_id: int | None
    name: str | None


# ---------- courses ----------


class CourseIn(StrictIn):
    id: Annotated[str, StringConstraints(min_length=1, max_length=64, pattern=SLUG)]
    title: Title
    description: Description = ""
    credits: Annotated[int, Field(gt=0, le=60)]
    level: Level = "beginner"
    is_elective: bool = False


class CourseUpdate(StrictIn):
    title: Title
    description: Description = ""
    credits: Annotated[int, Field(gt=0, le=60)]
    level: Level
    is_elective: bool = False


class CourseOut(CamelModel):
    id: str
    title: str
    description: str
    credits: int
    level: str
    is_elective: bool
    likes: int
    enrolled_count: int
    lessons_count: int
    duration_seconds: int


class StatsOut(CamelModel):
    courses: int
    students: int
    enrollments: int
    likes: int
    lessons: int


# ---------- students & enrollments ----------


class StudentIn(StrictIn):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    email: Email
    age: Annotated[int, Field(ge=10, le=120)] | None = None


class StudentOut(CamelModel):
    id: int
    name: str
    email: str
    age: int | None = None


class EnrollmentIn(StrictIn):
    course_id: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    student_id: int | None = None


class EnrollmentOut(CamelModel):
    id: int
    course_id: str
    student_id: int
    enrolled_at: datetime | None = None


class EnrollmentDetails(EnrollmentOut):
    course_title: str
    student_name: str


# ---------- lessons ----------


class LessonIn(StrictIn):
    title: Title
    description: Description = ""
    duration_seconds: Annotated[int, Field(ge=1, le=21600)]
    position: Annotated[int, Field(ge=1, le=10000)] | None = None
    is_preview: bool = False


class LessonUpdate(StrictIn):
    title: Title
    description: Description = ""
    duration_seconds: Annotated[int, Field(ge=1, le=21600)]
    position: Annotated[int, Field(ge=1, le=10000)]
    is_preview: bool = False


class LessonPublic(CamelModel):
    """Поля публичного списка уроков (гость и студент)."""

    id: int
    position: int
    title: str
    duration_seconds: int
    is_preview: bool


class LessonAdmin(LessonPublic):
    description: str
    has_video: bool
    video_type: str | None
    video_size: int | None


class LessonOut(CamelModel):
    id: int
    course_id: str
    position: int
    title: str
    description: str
    duration_seconds: int
    is_preview: bool
    has_video: bool
    video_type: str | None = None
    video_size: int | None = None


class ProgressIn(StrictIn):
    completed: bool


class ProgressOut(CamelModel):
    completed_lesson_ids: list[int]
    completed_lessons: int
    total_lessons: int
    percent: int
    next_lesson_id: int | None
    resume_lesson_id: int | None = None
    resume_position_seconds: int = 0


class PositionIn(StrictIn):
    position_seconds: Annotated[int, Field(ge=0, le=21600)]


class PositionOut(CamelModel):
    lesson_id: int
    position_seconds: int


# ---------- AI ----------


class RecommendIn(StrictIn):
    interests: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class Recommendation(CamelModel):
    course_id: str
    title: str
    reason: str


class RecommendOut(CamelModel):
    recommendations: list[Recommendation]
    mode: str
    model: str


class AskIn(StrictIn):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class Source(CamelModel):
    course_id: str
    title: str
    score: float


class AskOut(CamelModel):
    answer: str
    sources: list[Source]
    mode: str
    model: str | None


class SearchHit(CamelModel):
    course_id: str
    title: str
    score: float


class SimilarCourse(CamelModel):
    course_id: str
    title: str
    level: str
    score: float


class TicketOut(CamelModel):
    ticket: str
    expires_in: int


class FavoriteOut(CamelModel):
    course_id: str
    favorite: bool
