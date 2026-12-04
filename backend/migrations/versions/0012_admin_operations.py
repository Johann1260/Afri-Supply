"""Administration : rapprochement des paiements (A4.1-A4.2), appel et recommandation de sourcing
(A3.2, A3.9), médiation à trois des litiges (A5.2).

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-04
"""
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        create table public.reconciliation_notes (
            key text primary key,
            note text not null check (char_length(note) between 3 and 1000),
            resolved_by uuid references public.users(id) on delete set null,
            resolved_at timestamptz not null default now()
        )""")
    op.execute("""alter table public.rfqs add column sourcing_call_at timestamptz,
                  add column sourcing_recommendation text,
                  add column recommendation_published_at timestamptz""")
    op.execute("""
        create table public.dispute_messages (
            id uuid primary key default gen_random_uuid(),
            dispute_id uuid not null references public.disputes(id) on delete cascade,
            author_id uuid references public.users(id) on delete set null,
            author_role text not null check (author_role in ('buyer','supplier','admin')),
            content text not null check (char_length(content) between 1 and 3000),
            created_at timestamptz not null default now()
        )""")
    op.execute("create index dispute_messages_dispute_idx on public.dispute_messages (dispute_id, created_at)")
    for t in ("reconciliation_notes", "dispute_messages"):
        op.execute(f"alter table public.{t} enable row level security")


def downgrade() -> None:
    op.execute("drop table public.dispute_messages")
    op.execute("alter table public.rfqs drop column sourcing_call_at, drop column sourcing_recommendation, "
               "drop column recommendation_published_at")
    op.execute("drop table public.reconciliation_notes")
