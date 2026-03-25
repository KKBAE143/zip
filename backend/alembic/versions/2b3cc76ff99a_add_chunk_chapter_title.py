"""add_chunk_chapter_title

Revision ID: 2b3cc76ff99a
Revises: 
Create Date: 2026-03-25 00:25:31.978900
"""
from alembic import op
import sqlalchemy as sa



# revision identifiers, used by Alembic.
revision = '2b3cc76ff99a'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()

    def _col_exists(table, col):
        result = bind.execute(sa.text(
            "SELECT column_name FROM information_schema.columns WHERE table_name=:t AND column_name=:c"
        ), {"t": table, "c": col})
        return result.fetchone() is not None

    if not _col_exists('chunks', 'chapter_title'):
        op.add_column('chunks', sa.Column('chapter_title', sa.String(), nullable=True))


def downgrade() -> None:
    pass
