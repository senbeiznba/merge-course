"""Модели SQLAlchemy. Схема меняется только миграциями Alembic (API-03).

Ограничения живут в БД (API-06): CHECK, UNIQUE, внешние ключи с осознанным ON DELETE,
индексы на внешних ключах и на полях фильтрации и сортировки.
"""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, REAL
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db import Base

LEVELS = ("beginner", "intermediate", "advanced")
ROLES = ("student", "admin")
VIDEO_TYPES = ("mp4", "webm")


class Course(Base):
    __tablename__ = "courses"
    __table_args__ = (
        CheckConstraint(r"id ~ '^[a-z0-9]+(-[a-z0-9]+)*$' AND char_length(id) <= 64", name="id_slug"),
        CheckConstraint("char_length(title) BETWEEN 3 AND 120", name="title_length"),
        CheckConstraint("char_length(description) <= 2000", name="description_length"),
        CheckConstraint("credits > 0", name="credits_positive"),
        CheckConstraint("likes >= 0", name="likes_non_negative"),
        CheckConstraint("level IN ('beginner', 'intermediate', 'advanced')", name="level_allowed"),
        Index("courses_likes_id_idx", "likes", "id"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(120), index=True)
    description: Mapped[str] = mapped_column(String(2000), default="", server_default="")
    credits: Mapped[int] = mapped_column(Integer)
    level: Mapped[str] = mapped_column(String(20), index=True, default="beginner", server_default="beginner")
    is_elective: Mapped[bool] = mapped_column(Boolean, index=True, default=False, server_default="false")
    likes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    enrollments: Mapped[list["Enrollment"]] = relationship(back_populates="course", passive_deletes=True)
    lessons: Mapped[list["Lesson"]] = relationship(back_populates="course", passive_deletes=True)


class Student(Base):
    __tablename__ = "students"
    __table_args__ = (
        CheckConstraint("char_length(name) BETWEEN 2 AND 100", name="name_length"),
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        CheckConstraint("age IS NULL OR age BETWEEN 10 AND 120", name="age_range"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    enrollments: Mapped[list["Enrollment"]] = relationship(back_populates="student", passive_deletes=True)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('student', 'admin')", name="role_allowed"),
        CheckConstraint("email = lower(email)", name="email_lowercase"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="student", server_default="student")
    student_id: Mapped[int | None] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"), unique=True, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    student: Mapped[Student | None] = relationship()


class Enrollment(Base):
    __tablename__ = "enrollments"
    __table_args__ = (UniqueConstraint("course_id", "student_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # RESTRICT: курс с записями удалить нельзя (409 course-has-enrollments, FR-07)
    course_id: Mapped[str] = mapped_column(ForeignKey("courses.id", ondelete="RESTRICT"))
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    enrolled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    course: Mapped[Course] = relationship(back_populates="enrollments")
    student: Mapped[Student] = relationship(back_populates="enrollments")


class Lesson(Base):
    __tablename__ = "lessons"
    __table_args__ = (
        CheckConstraint("position >= 1", name="position_positive"),
        CheckConstraint("char_length(title) BETWEEN 3 AND 120", name="title_length"),
        CheckConstraint("char_length(description) <= 2000", name="description_length"),
        CheckConstraint("duration_seconds BETWEEN 1 AND 21600", name="duration_range"),
        CheckConstraint("video_type IS NULL OR video_type IN ('mp4', 'webm')", name="video_type_allowed"),
        CheckConstraint("video_size IS NULL OR video_size > 0", name="video_size_positive"),
        CheckConstraint(
            "(video_key IS NULL AND video_type IS NULL AND video_size IS NULL)"
            " OR (video_key IS NOT NULL AND video_type IS NOT NULL AND video_size IS NOT NULL)",
            name="video_all_or_nothing",
        ),
        Index("lessons_course_id_position_idx", "course_id", "position", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[str] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(2000), default="", server_default="")
    duration_seconds: Mapped[int] = mapped_column(Integer)
    is_preview: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    video_key: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    video_type: Mapped[str | None] = mapped_column(String(10), nullable=True)
    video_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    course: Mapped[Course] = relationship(back_populates="lessons")

    @property
    def has_video(self) -> bool:
        return self.video_key is not None


class LessonProgress(Base):
    __tablename__ = "lesson_progress"

    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), primary_key=True)
    lesson_id: Mapped[int] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CourseEmbedding(Base):
    __tablename__ = "course_embeddings"
    __table_args__ = (CheckConstraint("cardinality(embedding) > 0", name="embedding_not_empty"),)

    course_id: Mapped[str] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True)
    model: Mapped[str] = mapped_column(String(100), index=True)
    content_hash: Mapped[str] = mapped_column(String(64))
    embedding: Mapped[list[float]] = mapped_column(ARRAY(REAL))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


# ---------- Фишки (раздел 5.10) ----------


class Favorite(Base):
    """Фишка «Избранное»: пара студент-курс уникальна (первичный ключ)."""

    __tablename__ = "favorites"

    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), primary_key=True)
    course_id: Mapped[str] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LessonPosition(Base):
    """Фишка «Продолжить с того же места»: последняя секунда просмотра урока."""

    __tablename__ = "lesson_positions"
    __table_args__ = (
        CheckConstraint("position_seconds >= 0 AND position_seconds <= 21600", name="position_range"),
        Index("lesson_positions_student_id_updated_at_idx", "student_id", "updated_at"),
    )

    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), primary_key=True)
    lesson_id: Mapped[int] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    position_seconds: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
