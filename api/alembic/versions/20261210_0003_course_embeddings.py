"""course embeddings

Эмбеддинги курсов для поиска по смыслу (AI-05): массив real[].

Revision ID: 0003
Revises: 0002
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003"
down_revision: str | None = '0002'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('course_embeddings',
    sa.Column('course_id', sa.String(length=64), nullable=False),
    sa.Column('model', sa.String(length=100), nullable=False),
    sa.Column('content_hash', sa.String(length=64), nullable=False),
    sa.Column('embedding', postgresql.ARRAY(sa.REAL()), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('cardinality(embedding) > 0', name=op.f('course_embeddings_embedding_not_empty_check')),
    sa.ForeignKeyConstraint(['course_id'], ['courses.id'], name=op.f('course_embeddings_course_id_fkey'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('course_id', name=op.f('course_embeddings_pkey'))
    )
    op.create_index(op.f('course_embeddings_model_idx'), 'course_embeddings', ['model'], unique=False)


def downgrade() -> None:
    op.drop_index('course_embeddings_model_idx', table_name='course_embeddings')
    op.drop_table('course_embeddings')
