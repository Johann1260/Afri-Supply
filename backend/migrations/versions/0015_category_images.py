"""Photo par catégorie (accueil, page Catégories).

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-04
"""
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        alter table public.categories add column if not exists image_url text
          check (image_url is null or (image_url like 'https://%' and char_length(image_url) <= 500))
    """)


def downgrade() -> None:
    op.execute("alter table public.categories drop column if exists image_url")
