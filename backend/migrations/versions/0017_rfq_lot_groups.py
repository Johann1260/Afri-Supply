"""Demandes par lots : plusieurs produits par lot. Chaque ligne de rfq_lots est un produit ;
lot_group porte le nom du lot qui la regroupe (ex. « Lot Acier », « Lot Boulonnerie »).

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-10
"""
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("alter table public.rfq_lots add column if not exists lot_group text "
               "check (lot_group is null or char_length(lot_group) <= 120)")


def downgrade() -> None:
    op.execute("alter table public.rfq_lots drop column if exists lot_group")
