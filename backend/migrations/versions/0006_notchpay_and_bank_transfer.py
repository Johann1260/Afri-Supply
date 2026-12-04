"""Paiement Mobile Money confirmé automatiquement (Notch Pay) et virement bancaire.

  * payment_transactions.payment_type : + 'notchpay' (MTN / Orange, confirmé par l'agrégateur)
    et 'bank_transfer' (gros montants, confirmé par un admin à réception du virement).
  * status : + 'expired' (virement non reçu dans le délai) et 'cancelled'.
  * provider_reference : identifiant de la transaction chez l'agrégateur.
  * expires_at / stock_reserved : un virement réserve le stock 72 h ; sans réception, la
    réservation est levée par la tâche quotidienne.
  * orders.payment_method : + 'notchpay', 'bank_transfer'.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-04
"""
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("alter table public.payment_transactions drop constraint if exists payment_transactions_payment_type_check")
    op.execute("alter table public.payment_transactions add constraint payment_transactions_payment_type_check "
               "check (payment_type in ('stripe','mobile_money','notchpay','bank_transfer'))")
    op.execute("alter table public.payment_transactions drop constraint if exists payment_transactions_status_check")
    op.execute("alter table public.payment_transactions add constraint payment_transactions_status_check check (status in "
               "('initiated','pending','paid','completed','failed','needs_review','expired','cancelled'))")
    op.execute("""
        alter table public.payment_transactions
          add column provider_reference text,
          add column expires_at timestamptz,
          add column stock_reserved boolean not null default false
    """)
    op.execute("create unique index payment_tx_provider_ref on public.payment_transactions (provider_reference) "
               "where provider_reference is not null")
    op.execute("create index payment_tx_transfer_expiry_idx on public.payment_transactions (expires_at) "
               "where payment_type = 'bank_transfer' and status = 'pending'")
    op.execute("alter table public.orders drop constraint if exists orders_payment_method_check")
    op.execute("alter table public.orders add constraint orders_payment_method_check check (payment_method in "
               "('stripe','mobile_money','rfq','notchpay','bank_transfer'))")


def downgrade() -> None:
    op.execute("alter table public.orders drop constraint if exists orders_payment_method_check")
    op.execute("alter table public.orders add constraint orders_payment_method_check check (payment_method in "
               "('stripe','mobile_money','rfq'))")
    op.execute("drop index if exists public.payment_tx_transfer_expiry_idx")
    op.execute("drop index if exists public.payment_tx_provider_ref")
    op.execute("alter table public.payment_transactions drop column if exists provider_reference, "
               "drop column if exists expires_at, drop column if exists stock_reserved")
