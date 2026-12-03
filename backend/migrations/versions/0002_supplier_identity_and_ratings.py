"""Identité légale fournisseur (NUI, RC) et notes fournisseur.

Champs et collection Mongo découverts au portage des routers suppliers/badges :
  * users.nui / users.rc_number — identifiants légaux publics (badge identity_verified) ;
  * notes globales d'un fournisseur par un acheteur (POST /suppliers/{id}/rate), qui ne sont
    liées ni à un produit ni à une commande : elles ne rentrent pas dans `reviews`.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-03
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("alter table public.users add column if not exists nui text")
    op.execute("alter table public.users add column if not exists rc_number text")
    op.execute("""
        create table public.supplier_ratings (
          supplier_id uuid not null references public.users(id) on delete cascade,
          buyer_id    uuid not null references public.users(id) on delete cascade,
          rating      numeric(2,1) not null check (rating between 1 and 5),
          comment     text not null default '' check (char_length(comment) <= 500),
          created_at  timestamptz not null default now(),
          updated_at  timestamptz not null default now(),
          primary key (supplier_id, buyer_id),             -- une note par acheteur (upsert)
          constraint supplier_ratings_parties_chk check (supplier_id <> buyer_id)
        )
    """)
    op.execute("create index supplier_ratings_supplier_idx on public.supplier_ratings (supplier_id, created_at desc)")
    op.execute("""
        create trigger supplier_ratings_updated_at before update on public.supplier_ratings
          for each row execute function public.set_updated_at()
    """)
    # Même règle que les autres tables : RLS active, aucun accès client direct.
    op.execute("alter table public.supplier_ratings enable row level security")
    op.execute("revoke all on public.supplier_ratings from anon, authenticated")


def downgrade() -> None:
    op.execute("drop table if exists public.supplier_ratings")
    op.execute("alter table public.users drop column if exists rc_number")
    op.execute("alter table public.users drop column if exists nui")
