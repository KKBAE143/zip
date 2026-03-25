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

    if not _col_exists('export_profiles', 'subtitle'):
        op.add_column('export_profiles', sa.Column('subtitle', sa.String(), nullable=True))
    if not _col_exists('export_profiles', 'institution'):
        op.add_column('export_profiles', sa.Column('institution', sa.String(), nullable=True))
    if not _col_exists('export_profiles', 'disclaimer'):
        op.add_column('export_profiles', sa.Column('disclaimer', sa.String(), nullable=True))
    if not _col_exists('export_profiles', 'preface'):
        op.add_column('export_profiles', sa.Column('preface', sa.String(), nullable=True))
    if not _col_exists('export_profiles', 'acknowledgements'):
        op.add_column('export_profiles', sa.Column('acknowledgements', sa.String(), nullable=True))
    if not _col_exists('export_profiles', 'toc_heading_levels'):
        op.add_column('export_profiles', sa.Column('toc_heading_levels', sa.Integer(), nullable=True))
    if not _col_exists('export_profiles', 'page_number_start'):
        op.add_column('export_profiles', sa.Column('page_number_start', sa.Integer(), nullable=True))
    if not _col_exists('export_profiles', 'page_number_format'):
        op.add_column('export_profiles', sa.Column('page_number_format', sa.String(), nullable=True))
    if not _col_exists('export_profiles', 'front_matter_sections'):
        op.add_column('export_profiles', sa.Column('front_matter_sections', sa.JSON(), nullable=True))

    if not _col_exists('manuscript_sections', 'approval_status'):
        op.add_column('manuscript_sections', sa.Column('approval_status', sa.String(), nullable=True))


def downgrade() -> None:
    pass
