"""Carnet d'adresses et créneau de livraison (B3.3), certificats joints aux devis et aux commandes
(F4.5, F5.4), commande « préparée » (F5.4), préférences de notification par canal (U.21).

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-04
"""
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        create table public.addresses (
            id uuid primary key default gen_random_uuid(),
            user_id uuid not null references public.users(id) on delete cascade,
            label text not null check (char_length(label) between 1 and 60),
            address text not null check (char_length(address) between 3 and 300),
            city text not null check (char_length(city) between 2 and 80),
            country text not null default 'Cameroun',
            contact_phone text,
            is_default boolean not null default false,
            created_at timestamptz not null default now()
        )""")
    op.execute("create index addresses_user_idx on public.addresses (user_id)")
    op.execute("create unique index addresses_one_default on public.addresses (user_id) where is_default")
    for t in ("payment_transactions", "orders"):
        op.execute(f"""alter table public.{t} add column delivery_date date,
                       add column delivery_window text check (delivery_window in ('morning','afternoon','evening'))""")
    op.execute("alter table public.orders add column prepared_at timestamptz")
    op.execute("""
        create table public.trade_documents (
            id uuid primary key default gen_random_uuid(),
            quotation_id uuid references public.quotations(id) on delete cascade,
            order_id uuid references public.orders(id) on delete cascade,
            uploader_id uuid references public.users(id) on delete set null,
            kind text not null default 'certificate' check (kind in ('certificate','datasheet','invoice','other')),
            ref text not null,
            name text not null check (char_length(name) between 1 and 200),
            created_at timestamptz not null default now(),
            check ((quotation_id is null) <> (order_id is null))
        )""")
    op.execute("create index trade_documents_quotation_idx on public.trade_documents (quotation_id) where quotation_id is not null")
    op.execute("create index trade_documents_order_idx on public.trade_documents (order_id) where order_id is not null")
    op.execute("alter table public.users add column notification_prefs jsonb not null default '{}'::jsonb")
    for t in ("addresses", "trade_documents"):
        op.execute(f"alter table public.{t} enable row level security")


def downgrade() -> None:
    op.execute("alter table public.users drop column notification_prefs")
    op.execute("drop table public.trade_documents")
    op.execute("alter table public.orders drop column prepared_at")
    for t in ("payment_transactions", "orders"):
        op.execute(f"alter table public.{t} drop column delivery_date, drop column delivery_window")
    op.execute("drop table public.addresses")
