"""Messagerie : pièce jointe par message et conversations marquées « résolu » (logigramme B8.3, B8.4).

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-04
"""
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("alter table public.messages add column attachment text, add column attachment_name text")
    op.execute("""
        create table public.conversation_flags (
            user_id uuid not null references public.users(id) on delete cascade,
            partner_id uuid not null references public.users(id) on delete cascade,
            resolved_at timestamptz not null default now(),
            primary key (user_id, partner_id)
        )""")
    op.execute("alter table public.conversation_flags enable row level security")


def downgrade() -> None:
    op.execute("drop table public.conversation_flags")
    op.execute("alter table public.messages drop column attachment, drop column attachment_name")
