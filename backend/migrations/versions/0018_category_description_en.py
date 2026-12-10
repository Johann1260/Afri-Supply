"""Description anglaise des catégories (site bilingue). Remplit les sept familles existantes.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-10
"""
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

EN = {
    "Construction BTP": "Cement, blocks, sand, paint, plumbing.",
    "Construction Métallique": "Rebar, sheets, tubes and sections.",
    "Maintenance Industrielle": "Parts, maintenance contracts, safety equipment.",
    "Agroalimentaire": "Cereals, cocoa, coffee, spices, oils.",
    "Emballages": "Woven bags, cartons, bottles, pallets.",
    "Énergie et équipements": "Generators, pumps, solar.",
    "Textile et EPI": "Wax prints, workwear, helmets and protective gear.",
}


def upgrade() -> None:
    op.execute("alter table public.categories add column if not exists description_en text")
    for name, en in EN.items():
        op.execute(f"update public.categories set description_en = '{en}' "
                   f"where name = '{name}' and description_en is null")


def downgrade() -> None:
    op.execute("alter table public.categories drop column if exists description_en")
