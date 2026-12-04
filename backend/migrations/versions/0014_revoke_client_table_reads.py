"""Audit de sécurité : plus aucune lecture directe des tables par le rôle « authenticated ».

Le jeton Realtime émis par /api/realtime/config (rôle authenticated, sub = utilisateur) ouvrait
aussi PostgREST : un fournisseur pouvait y lire le code de livraison de ses commandes (réservé à
l'acheteur), les commissions, etc. Le navigateur n'utilise que Broadcast (realtime.messages),
qui reste couvert par sa propre politique (0003). On retire donc les GRANT SELECT et les
politiques de lecture sur orders, messages, notifications et order_tracking.

Corrige aussi le search_path modifiable de set_updated_at (avertissement Supabase).

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-04
"""
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

_TABLES = ("orders", "messages", "notifications", "order_tracking")
_POLICIES = (("orders_select_party", "orders"), ("messages_select_own", "messages"),
             ("notifications_select_own", "notifications"), ("order_tracking_select_party", "order_tracking"))


def upgrade() -> None:
    for name, table in _POLICIES:
        op.execute(f"drop policy if exists {name} on public.{table}")
    op.execute(f"""
    do $$
    begin
      if exists (select 1 from pg_roles where rolname = 'authenticated') then
        revoke all on {", ".join("public." + t for t in _TABLES)} from authenticated;
      end if;
      if exists (select 1 from pg_roles where rolname = 'anon') then
        revoke all on {", ".join("public." + t for t in _TABLES)} from anon;
      end if;
    end $$;
    """)
    op.execute("alter function public.set_updated_at() set search_path = public, pg_temp")


def downgrade() -> None:
    op.execute("alter function public.set_updated_at() reset search_path")
    # Les lectures directes ne sont pas rétablies : elles exposaient des données sensibles.
