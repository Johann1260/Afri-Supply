"""Téléphone vérifié par SMS, verrouillage après échecs de connexion, KYC motivé, onboarding.

  * users.phone_verified : numéro confirmé par code SMS (connexion possible par téléphone).
    Un numéro vérifié n'appartient qu'à un compte.
  * users.failed_logins / locked_until : 5 échecs → connexion bloquée 15 minutes.
  * users.kyc_note : motif d'une demande de complément ou d'un refus, montré au fournisseur.
  * users.product_families : familles de produits déclarées par le fournisseur (catégories).

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-04
"""
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        alter table public.users
          add column phone_verified  boolean not null default false,
          add column failed_logins   smallint not null default 0,
          add column locked_until    timestamptz,
          add column kyc_note        text,
          add column product_families uuid[] not null default '{}'
    """)
    op.execute("create unique index users_verified_phone_uniq on public.users (phone) "
               "where phone_verified and deleted_at is null")


def downgrade() -> None:
    op.execute("drop index if exists public.users_verified_phone_uniq")
    op.execute("alter table public.users drop column if exists phone_verified, drop column if exists failed_logins, "
               "drop column if exists locked_until, drop column if exists kyc_note, "
               "drop column if exists product_families")
