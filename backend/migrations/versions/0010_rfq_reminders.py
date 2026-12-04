"""Relance automatique des fournisseurs consultés qui n'ont pas répondu (logigramme A3.7).

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-04
"""
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("alter table public.rfq_invitations add column reminded_at timestamptz")


def downgrade() -> None:
    op.execute("alter table public.rfq_invitations drop column reminded_at")
