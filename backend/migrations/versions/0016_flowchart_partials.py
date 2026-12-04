"""Étapes partielles du logigramme : prix réservé 24 h (B2.5), prix de référence des promotions (F3.2),
attributs par famille (A6.5, F2.2), nuance et certificats par lot (B5.3), pièces jointes des demandes
validées par l'équipe (B5.5), fil rattaché à une commande ou une demande (B8.1), capacité fournisseur
(F1.3), note de l'équipe sur un devis (A3.8), signalement d'un message ou d'un avis (U.19).

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-05
"""
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def _run(sql: str) -> None:
    for stmt in sql.split(";"):
        if stmt.strip():
            op.execute(stmt)


def upgrade() -> None:
    _run("""
        alter table public.cart_items add column if not exists reserved_price numeric(14,2)
          check (reserved_price is null or reserved_price >= 0);
        alter table public.products add column if not exists reference_price numeric(14,2)
          check (reference_price is null or reference_price >= 0);
        alter table public.products add column if not exists price_raised_at timestamptz;
        alter table public.categories add column if not exists attributes text[] not null default '{}';
        alter table public.rfq_lots add column if not exists grade text
          check (grade is null or char_length(grade) <= 120);
        alter table public.rfq_lots add column if not exists certificates text[] not null default '{}';
        alter table public.rfqs add column if not exists attachments_approved boolean not null default false;
        alter table public.messages add column if not exists order_id uuid references public.orders(id) on delete set null;
        alter table public.messages add column if not exists rfq_id uuid references public.rfqs(id) on delete set null;
        alter table public.users add column if not exists capacity text
          check (capacity is null or char_length(capacity) <= 300);
        alter table public.payouts drop constraint if exists payouts_status_check;
        alter table public.payouts add constraint payouts_status_check
          check (status in ('due', 'batched', 'sent', 'failed', 'paid'));
        alter table public.quotations add column if not exists admin_note text
          check (admin_note is null or char_length(admin_note) <= 1000);

        create table if not exists public.content_reports (
          id uuid primary key default gen_random_uuid(),
          kind text not null check (kind in ('message', 'review')),
          target_id uuid not null,
          reporter_id uuid not null references public.users(id) on delete cascade,
          reason text not null check (char_length(reason) between 2 and 80),
          details text not null default '' check (char_length(details) <= 1000),
          status text not null default 'open' check (status in ('open', 'dismissed', 'actioned')),
          created_at timestamptz not null default now(),
          handled_by uuid references public.users(id),
          handled_at timestamptz,
          unique (kind, target_id, reporter_id)
        );
        create index if not exists content_reports_open_idx on public.content_reports (status, created_at desc);
        alter table public.content_reports enable row level security;
    """)
    op.execute("""
    do $$
    begin
      if exists (select 1 from pg_roles where rolname = 'authenticated') then
        revoke all on public.content_reports from authenticated;
      end if;
      if exists (select 1 from pg_roles where rolname = 'anon') then
        revoke all on public.content_reports from anon;
      end if;
    end $$;
    """)


def downgrade() -> None:
    _run("""
        drop table if exists public.content_reports;
        alter table public.payouts drop constraint if exists payouts_status_check;
        alter table public.payouts add constraint payouts_status_check check (status in ('due', 'batched', 'paid'));
        alter table public.quotations drop column if exists admin_note;
        alter table public.users drop column if exists capacity;
        alter table public.messages drop column if exists rfq_id;
        alter table public.messages drop column if exists order_id;
        alter table public.rfqs drop column if exists attachments_approved;
        alter table public.rfq_lots drop column if exists certificates;
        alter table public.rfq_lots drop column if exists grade;
        alter table public.categories drop column if exists attributes;
        alter table public.products drop column if exists price_raised_at;
        alter table public.products drop column if exists reference_price;
        alter table public.cart_items drop column if exists reserved_price;
    """)
