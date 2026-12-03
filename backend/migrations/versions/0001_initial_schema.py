"""Schéma initial (db/schema.sql) : tables, contraintes, index, RLS.

Revision ID: 0001
Revises:
Create Date: 2026-12-03
"""
from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SCHEMA_SQL = Path(__file__).resolve().parents[2] / "db" / "schema.sql"


def _exec_script(sql: str) -> None:
    """Exécute un script multi-instructions (blocs DO $$ compris).
    asyncpg prépare chaque requête et refuse plusieurs instructions : on passe par
    le protocole simple de la connexion asyncpg sous-jacente."""
    bind = op.get_bind()
    bind.connection.dbapi_connection.run_async(lambda conn: conn.execute(sql))


def upgrade() -> None:
    _exec_script(SCHEMA_SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    _exec_script("""
        drop table if exists public.otp_codes, public.admin_logs, public.blog_posts,
          public.actualites, public.notifications, public.bypass_attempts, public.messages,
          public.reviews, public.disputes, public.trade_assurance, public.order_tracking,
          public.order_items, public.orders, public.quotations, public.rfqs,
          public.payment_transactions, public.cart_items, public.storefronts,
          public.product_views, public.favorites, public.products, public.categories,
          public.users cascade;
        drop function if exists public.set_updated_at();
    """)
