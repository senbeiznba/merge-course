"""features: favorites, lesson positions

Фишки: «Избранное» и «Продолжить с того же места» (раздел 5.10).

Revision ID: 0004
Revises: 0003
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004"
down_revision: str | None = '0003'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('favorites',
    sa.Column('student_id', sa.Integer(), nullable=False),
    sa.Column('course_id', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['course_id'], ['courses.id'], name=op.f('favorites_course_id_fkey'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['student_id'], ['students.id'], name=op.f('favorites_student_id_fkey'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('student_id', 'course_id', name=op.f('favorites_pkey'))
    )
    op.create_index(op.f('favorites_course_id_idx'), 'favorites', ['course_id'], unique=False)
    op.create_table('lesson_positions',
    sa.Column('student_id', sa.Integer(), nullable=False),
    sa.Column('lesson_id', sa.Integer(), nullable=False),
    sa.Column('position_seconds', sa.Integer(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('position_seconds >= 0 AND position_seconds <= 21600', name=op.f('lesson_positions_position_range_check')),
    sa.ForeignKeyConstraint(['lesson_id'], ['lessons.id'], name=op.f('lesson_positions_lesson_id_fkey'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['student_id'], ['students.id'], name=op.f('lesson_positions_student_id_fkey'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('student_id', 'lesson_id', name=op.f('lesson_positions_pkey'))
    )
    op.create_index(op.f('lesson_positions_lesson_id_idx'), 'lesson_positions', ['lesson_id'], unique=False)
    op.create_index('lesson_positions_student_id_updated_at_idx', 'lesson_positions', ['student_id', 'updated_at'], unique=False)


def downgrade() -> None:
    op.drop_index('lesson_positions_lesson_id_idx', table_name='lesson_positions')
    op.drop_index('lesson_positions_student_id_updated_at_idx', table_name='lesson_positions')
    op.drop_table('lesson_positions')
    op.drop_index('favorites_course_id_idx', table_name='favorites')
    op.drop_table('favorites')
