"""core: courses, students, users, enrollments

Ядро каталога: курсы, студенты, учётные записи и записи на курсы (FR, SEC).

Revision ID: 0001
Revises: 
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('courses',
    sa.Column('id', sa.String(length=64), nullable=False),
    sa.Column('title', sa.String(length=120), nullable=False),
    sa.Column('description', sa.String(length=2000), server_default='', nullable=False),
    sa.Column('credits', sa.Integer(), nullable=False),
    sa.Column('level', sa.String(length=20), server_default='beginner', nullable=False),
    sa.Column('is_elective', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('likes', sa.Integer(), server_default='0', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("id ~ '^[a-z0-9]+(-[a-z0-9]+)*$' AND char_length(id) <= 64", name=op.f('courses_id_slug_check')),
    sa.CheckConstraint("level IN ('beginner', 'intermediate', 'advanced')", name=op.f('courses_level_allowed_check')),
    sa.CheckConstraint('char_length(description) <= 2000', name=op.f('courses_description_length_check')),
    sa.CheckConstraint('char_length(title) BETWEEN 3 AND 120', name=op.f('courses_title_length_check')),
    sa.CheckConstraint('credits > 0', name=op.f('courses_credits_positive_check')),
    sa.CheckConstraint('likes >= 0', name=op.f('courses_likes_non_negative_check')),
    sa.PrimaryKeyConstraint('id', name=op.f('courses_pkey'))
    )
    op.create_index(op.f('courses_is_elective_idx'), 'courses', ['is_elective'], unique=False)
    op.create_index(op.f('courses_level_idx'), 'courses', ['level'], unique=False)
    op.create_index('courses_likes_id_idx', 'courses', ['likes', 'id'], unique=False)
    op.create_index(op.f('courses_title_idx'), 'courses', ['title'], unique=False)
    op.create_table('students',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('age', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('age IS NULL OR age BETWEEN 10 AND 120', name=op.f('students_age_range_check')),
    sa.CheckConstraint('char_length(name) BETWEEN 2 AND 100', name=op.f('students_name_length_check')),
    sa.CheckConstraint('email = lower(email)', name=op.f('students_email_lowercase_check')),
    sa.PrimaryKeyConstraint('id', name=op.f('students_pkey')),
    sa.UniqueConstraint('email', name=op.f('students_email_key'))
    )
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('role', sa.String(length=20), server_default='student', nullable=False),
    sa.Column('student_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("role IN ('student', 'admin')", name=op.f('users_role_allowed_check')),
    sa.CheckConstraint('email = lower(email)', name=op.f('users_email_lowercase_check')),
    sa.ForeignKeyConstraint(['student_id'], ['students.id'], name=op.f('users_student_id_fkey'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('users_pkey')),
    sa.UniqueConstraint('email', name=op.f('users_email_key')),
    sa.UniqueConstraint('student_id', name=op.f('users_student_id_key'))
    )
    op.create_table('enrollments',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('course_id', sa.String(length=64), nullable=False),
    sa.Column('student_id', sa.Integer(), nullable=False),
    sa.Column('enrolled_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['course_id'], ['courses.id'], name=op.f('enrollments_course_id_fkey'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['student_id'], ['students.id'], name=op.f('enrollments_student_id_fkey'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('enrollments_pkey')),
    sa.UniqueConstraint('course_id', 'student_id', name=op.f('enrollments_course_id_student_id_key'))
    )
    op.create_index(op.f('enrollments_student_id_idx'), 'enrollments', ['student_id'], unique=False)


def downgrade() -> None:
    op.drop_index('enrollments_student_id_idx', table_name='enrollments')
    op.drop_table('enrollments')
    op.drop_table('users')
    op.drop_table('students')
    op.drop_index('courses_is_elective_idx', table_name='courses')
    op.drop_index('courses_level_idx', table_name='courses')
    op.drop_index('courses_likes_id_idx', table_name='courses')
    op.drop_index('courses_title_idx', table_name='courses')
    op.drop_table('courses')
