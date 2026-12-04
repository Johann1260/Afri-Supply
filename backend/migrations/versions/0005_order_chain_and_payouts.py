"""Chaîne de commande complète, commission et reversements aux fournisseurs.

  * platform_settings : réglages modifiables par l'administration (taux de commission par défaut).
  * categories.commission_rate : taux propre à une famille de produits (sinon le taux par défaut).
  * products.lead_time_days : délai d'expédition promis après acceptation de la commande.
  * orders : commission figée à la commande, acceptation et date limite d'expédition,
    transporteur et numéro de suivi, code de réception remis à l'acheteur, réception
    (conforme / partielle / non conforme), annulation tracée (qui, pourquoi, quand).
  * payouts : ce que la plateforme doit à un fournisseur pour une commande dont le séquestre
    est libéré (brut, commission, net). Réglés par lots.
  * payout_batches : lot de virements préparé par un admin et approuvé par un AUTRE admin
    (double signature) avant d'être marqué payé avec la référence de l'opération.
  * users.payout_details : où verser l'argent du fournisseur (Mobile Money ou banque) ;
    users.vat_registered : fournisseur assujetti à la TVA (factures HT / TVA / TTC).
  * disputes : décision chiffrée (remboursement total, partiel, ou libération).
  * refunds.reason : + 'partial_stockout' (rupture partielle déclarée par le fournisseur).

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-04
"""
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        create table public.platform_settings (
          key        text primary key,
          value      jsonb not null,
          updated_at timestamptz not null default now(),
          updated_by uuid references public.users(id) on delete set null
        )
    """)
    op.execute("insert into public.platform_settings (key, value) values ('commission_default', '5.0'::jsonb)")

    op.execute("alter table public.categories add column commission_rate numeric(5,2) "
               "check (commission_rate between 0 and 50)")
    op.execute("alter table public.products add column lead_time_days smallint not null default 3 "
               "check (lead_time_days between 0 and 90)")

    op.execute("""
        alter table public.orders
          add column commission_rate   numeric(5,2) not null default 0 check (commission_rate between 0 and 50),
          add column commission_amount numeric(14,2) not null default 0 check (commission_amount >= 0),
          add column accepted_at       timestamptz,
          add column ship_by           timestamptz,
          add column late_alerted_at   timestamptz,
          add column carrier           text check (char_length(carrier) <= 120),
          add column tracking_number   text check (char_length(tracking_number) <= 120),
          add column delivery_code     text check (delivery_code ~ '^[0-9]{6}$'),
          add column delivery_code_attempts smallint not null default 0,
          add column delivery_proof    text,
          add column reception_status  text check (reception_status in ('conforming','partial','non_conforming')),
          add column reception_note    text,
          add column received_at       timestamptz,
          add column cancel_reason     text,
          add column cancelled_by      text check (cancelled_by in ('buyer','supplier','system','admin')),
          add column cancelled_at      timestamptz,
          add column refunded_amount   numeric(14,2) not null default 0 check (refunded_amount >= 0)
    """)
    # Commandes en attente d'acceptation : balayées par la tâche d'annulation automatique (72 h)
    op.execute("create index orders_pending_paid_idx on public.orders (created_at) "
               "where status = 'pending' and payment_status = 'paid'")
    op.execute("create index orders_ship_by_idx on public.orders (ship_by) "
               "where status in ('confirmed','processing','quality_check') and late_alerted_at is null")

    op.execute("alter table public.users add column payout_details jsonb")
    # Fournisseur assujetti à la TVA : ses factures détaillent HT / TVA 19,25 % / TTC
    op.execute("alter table public.users add column vat_registered boolean not null default false")

    op.execute("""
        create table public.payout_batches (
          id          uuid primary key default gen_random_uuid(),
          status      text not null default 'draft' check (status in ('draft','approved','paid','cancelled')),
          total       numeric(14,2) not null default 0 check (total >= 0),
          created_by  uuid not null references public.users(id),
          approved_by uuid references public.users(id),
          paid_by     uuid references public.users(id),
          reference   text,
          created_at  timestamptz not null default now(),
          approved_at timestamptz,
          paid_at     timestamptz,
          -- Double signature : celui qui prépare le lot ne peut pas l'approuver
          constraint payout_batches_two_sig_chk check (approved_by is null or approved_by <> created_by),
          constraint payout_batches_paid_chk check (status <> 'paid' or (reference is not null and approved_by is not null))
        )
    """)
    op.execute("""
        create table public.payouts (
          id          uuid primary key default gen_random_uuid(),
          supplier_id uuid not null references public.users(id) on delete restrict,
          order_id    uuid not null unique references public.orders(id) on delete restrict,
          gross       numeric(14,2) not null check (gross >= 0),
          commission  numeric(14,2) not null check (commission >= 0),
          net         numeric(14,2) not null check (net >= 0),
          status      text not null default 'due' check (status in ('due','batched','paid')),
          batch_id    uuid references public.payout_batches(id) on delete set null,
          created_at  timestamptz not null default now(),
          paid_at     timestamptz,
          constraint payouts_net_chk check (net = gross - commission),
          constraint payouts_batch_chk check (status = 'due' or batch_id is not null)
        )
    """)
    op.execute("create index payouts_supplier_idx on public.payouts (supplier_id, created_at desc)")
    op.execute("create index payouts_due_idx on public.payouts (created_at) where status = 'due'")

    op.execute("""
        alter table public.disputes
          add column decision      text check (decision in ('refund_full','refund_partial','release')),
          add column refund_amount numeric(14,2) check (refund_amount >= 0),
          add column admin_note    text
    """)

    op.execute("alter table public.refunds drop constraint if exists refunds_reason_check")
    op.execute("alter table public.refunds add constraint refunds_reason_check check (reason in "
               "('stock_shortfall','order_cancelled','dispute','partial_stockout','transfer_expired'))")

    for t in ("platform_settings", "payout_batches", "payouts"):
        op.execute(f"alter table public.{t} enable row level security")
        op.execute(f"revoke all on public.{t} from anon, authenticated")


def downgrade() -> None:
    op.execute("alter table public.refunds drop constraint if exists refunds_reason_check")
    op.execute("alter table public.refunds add constraint refunds_reason_check check (reason in "
               "('stock_shortfall','order_cancelled','dispute'))")
    op.execute("alter table public.disputes drop column if exists decision, drop column if exists refund_amount, "
               "drop column if exists admin_note")
    op.execute("drop table if exists public.payouts")
    op.execute("drop table if exists public.payout_batches")
    op.execute("alter table public.users drop column if exists payout_details, drop column if exists vat_registered")
    op.execute("drop index if exists public.orders_ship_by_idx")
    op.execute("drop index if exists public.orders_pending_paid_idx")
    for c in ("commission_rate", "commission_amount", "accepted_at", "ship_by", "late_alerted_at", "carrier",
              "tracking_number", "delivery_code", "delivery_code_attempts", "delivery_proof", "reception_status",
              "reception_note", "received_at", "cancel_reason", "cancelled_by", "cancelled_at", "refunded_amount"):
        op.execute(f"alter table public.orders drop column if exists {c}")
    op.execute("alter table public.products drop column if exists lead_time_days")
    op.execute("alter table public.categories drop column if exists commission_rate")
    op.execute("drop table if exists public.platform_settings")
