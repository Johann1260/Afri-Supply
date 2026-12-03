"""Frais de livraison connus avant paiement, et remboursements tracés.

  * delivery_rates : tarif de livraison d'un fournisseur par ville (city = '*' pour « autres
    villes »). Le panier est chiffré avec ces tarifs AVANT le paiement : l'acheteur paie
    marchandise + livraison, et le séquestre couvre les deux.
  * payment_transactions.delivery_quote : frais figés par fournisseur au moment du paiement,
    comme cart_snapshot fige les prix.
  * refunds : chaque somme due à un acheteur (rupture de stock après paiement, annulation
    d'une commande payée) devient une ligne « pending », soldée par un admin avec la
    référence de l'opération (Mobile Money, virement, remboursement carte).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-03
"""
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        create table public.delivery_rates (
          supplier_id uuid not null references public.users(id) on delete cascade,
          city        text not null check (char_length(city) between 1 and 80),
          fee         numeric(14,2) not null check (fee >= 0 and fee <= 500000),
          lead_days   smallint check (lead_days between 0 and 60),
          created_at  timestamptz not null default now(),
          updated_at  timestamptz not null default now(),
          primary key (supplier_id, city)
        )
    """)
    op.execute("""
        create trigger delivery_rates_updated_at before update on public.delivery_rates
          for each row execute function public.set_updated_at()
    """)
    op.execute("alter table public.payment_transactions "
               "add column if not exists delivery_quote jsonb not null default '{}'::jsonb")
    op.execute("""
        create table public.refunds (
          id                     uuid primary key default gen_random_uuid(),
          payment_transaction_id uuid references public.payment_transactions(id),
          order_id               uuid references public.orders(id) on delete set null,
          buyer_id               uuid not null references public.users(id) on delete restrict,
          amount                 numeric(14,2) not null check (amount > 0),
          reason                 text not null check (reason in ('stock_shortfall','order_cancelled','dispute')),
          details                text not null default '',
          status                 text not null default 'pending' check (status in ('pending','completed')),
          method                 text,
          reference              text,
          created_at             timestamptz not null default now(),
          completed_at           timestamptz,
          completed_by           uuid references public.users(id),
          constraint refunds_completed_chk check (status <> 'completed' or reference is not null)
        )
    """)
    op.execute("create index refunds_pending_idx on public.refunds (created_at) where status = 'pending'")
    op.execute("create index refunds_buyer_idx on public.refunds (buyer_id, created_at desc)")
    # Une seule ligne de remboursement par commande annulée (idempotence des annulations)
    op.execute("create unique index refunds_one_per_cancel on public.refunds (order_id) "
               "where reason = 'order_cancelled'")
    for t in ("delivery_rates", "refunds"):
        op.execute(f"alter table public.{t} enable row level security")
        op.execute(f"revoke all on public.{t} from anon, authenticated")


def downgrade() -> None:
    op.execute("drop table if exists public.refunds")
    op.execute("alter table public.payment_transactions drop column if exists delivery_quote")
    op.execute("drop table if exists public.delivery_rates")
