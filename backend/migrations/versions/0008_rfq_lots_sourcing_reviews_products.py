"""Devis par lots, sourcing accompagné, avis multicritères, fiches produit enrichies.

RFQ
  * rfqs.mode : 'standard' (public ou privé), 'express' (envoyée à 5 à 8 fournisseurs
    qualifiés de la famille), 'accompanied' (AfriSupply source pour l'acheteur).
  * rfqs.sourcing_status / assigned_admin_id : suivi du sourcing accompagné.
  * rfqs.closes_at : date limite de réponse. rfqs.rfq_type : + 'invited'.
  * rfq_lots : une RFQ peut regrouper plusieurs lots (quantité, unité, spécifications).
  * rfq_invitations : fournisseurs sollicités ; déclin motivé possible.
  * rfq_questions : questions des fournisseurs, réponses de l'acheteur visibles de tous.
  * quotations.delivery_fee : livraison chiffrée dans le devis (payée avec la commande).
  * quotation_lines : prix par lot, conformité déclarée, lot attribué ou non.
Produits
  * price_tiers (prix dégressifs), norms, documents (fiches techniques), promo_price et
    dates de promotion (gratuites), reject_reason, is_hidden (masqué par l'administration).
  * product_reports : signalements des acheteurs.
Avis
  * reviews.criteria (qualité, conformité, délai, communication), réponse du fournisseur.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-04
"""
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("alter table public.rfqs drop constraint if exists rfqs_rfq_type_check")
    op.execute("alter table public.rfqs add constraint rfqs_rfq_type_check check (rfq_type in ('private','public','invited'))")
    op.execute("""
        alter table public.rfqs
          add column mode text not null default 'standard' check (mode in ('standard','express','accompanied')),
          add column sourcing_status text check (sourcing_status in ('new','qualifying','sourcing','quotes_ready','closed')),
          add column assigned_admin_id uuid references public.users(id) on delete set null,
          add column closes_at timestamptz
    """)
    op.execute("create index rfqs_accompanied_idx on public.rfqs (created_at) where mode = 'accompanied'")
    op.execute("""
        create table public.rfq_lots (
          id             uuid primary key default gen_random_uuid(),
          rfq_id         uuid not null references public.rfqs(id) on delete cascade,
          position       smallint not null check (position between 1 and 50),
          title          text not null check (char_length(title) between 2 and 200),
          quantity       integer not null check (quantity > 0),
          unit           text not null default 'unité',
          specifications text,
          target_price   numeric(14,2) check (target_price >= 0),
          unique (rfq_id, position)
        )
    """)
    op.execute("""
        create table public.rfq_invitations (
          rfq_id         uuid not null references public.rfqs(id) on delete cascade,
          supplier_id    uuid not null references public.users(id) on delete cascade,
          created_at     timestamptz not null default now(),
          declined_at    timestamptz,
          decline_reason text,
          primary key (rfq_id, supplier_id)
        )
    """)
    op.execute("create index rfq_invitations_supplier_idx on public.rfq_invitations (supplier_id, created_at desc)")
    op.execute("""
        create table public.rfq_questions (
          id          uuid primary key default gen_random_uuid(),
          rfq_id      uuid not null references public.rfqs(id) on delete cascade,
          supplier_id uuid not null references public.users(id) on delete cascade,
          question    text not null check (char_length(question) between 3 and 2000),
          answer      text,
          created_at  timestamptz not null default now(),
          answered_at timestamptz
        )
    """)
    op.execute("create index rfq_questions_rfq_idx on public.rfq_questions (rfq_id, created_at)")
    op.execute("alter table public.quotations add column delivery_fee numeric(14,2) not null default 0 "
               "check (delivery_fee between 0 and 500000)")
    op.execute("""
        create table public.quotation_lines (
          id           uuid primary key default gen_random_uuid(),
          quotation_id uuid not null references public.quotations(id) on delete cascade,
          lot_id       uuid not null references public.rfq_lots(id) on delete cascade,
          unit_price   numeric(14,2) not null check (unit_price >= 0),
          quantity     integer not null check (quantity > 0),
          compliant    boolean not null default true,
          note         text,
          awarded      boolean not null default false,
          unique (quotation_id, lot_id)
        )
    """)
    # Un lot n'est attribué qu'une fois
    op.execute("create unique index quotation_lines_one_award on public.quotation_lines (lot_id) where awarded")

    op.execute("""
        alter table public.products
          add column price_tiers     jsonb not null default '[]'::jsonb,
          add column norms           text,
          add column documents       text[] not null default '{}',
          add column promo_price     numeric(14,2) check (promo_price >= 0),
          add column promo_starts_at timestamptz,
          add column promo_ends_at   timestamptz,
          add column reject_reason   text,
          add column is_hidden       boolean not null default false,
          add constraint products_promo_chk check (promo_price is null or
              (promo_starts_at is not null and promo_ends_at is not null and promo_ends_at > promo_starts_at))
    """)
    op.execute("create index products_promo_idx on public.products (promo_ends_at) where promo_price is not null")
    op.execute("""
        create table public.product_reports (
          id          uuid primary key default gen_random_uuid(),
          product_id  uuid not null references public.products(id) on delete cascade,
          reporter_id uuid not null references public.users(id) on delete cascade,
          reason      text not null check (reason in ('counterfeit','misleading','prohibited','price','other')),
          details     text not null default '',
          status      text not null default 'open' check (status in ('open','dismissed','actioned')),
          created_at  timestamptz not null default now(),
          handled_by  uuid references public.users(id),
          handled_at  timestamptz,
          unique (product_id, reporter_id)
        )
    """)
    op.execute("create index product_reports_open_idx on public.product_reports (created_at) where status = 'open'")

    op.execute("""
        alter table public.reviews
          add column criteria       jsonb not null default '{}'::jsonb,
          add column supplier_reply text,
          add column replied_at     timestamptz
    """)
    for t in ("rfq_lots", "rfq_invitations", "rfq_questions", "quotation_lines", "product_reports"):
        op.execute(f"alter table public.{t} enable row level security")
        op.execute(f"revoke all on public.{t} from anon, authenticated")


def downgrade() -> None:
    op.execute("alter table public.reviews drop column if exists criteria, drop column if exists supplier_reply, "
               "drop column if exists replied_at")
    op.execute("drop table if exists public.product_reports")
    op.execute("alter table public.products drop constraint if exists products_promo_chk")
    for c in ("price_tiers", "norms", "documents", "promo_price", "promo_starts_at", "promo_ends_at",
              "reject_reason", "is_hidden"):
        op.execute(f"alter table public.products drop column if exists {c}")
    op.execute("drop table if exists public.quotation_lines")
    op.execute("alter table public.quotations drop column if exists delivery_fee")
    op.execute("drop table if exists public.rfq_questions")
    op.execute("drop table if exists public.rfq_invitations")
    op.execute("drop table if exists public.rfq_lots")
    op.execute("alter table public.rfqs drop column if exists mode, drop column if exists sourcing_status, "
               "drop column if exists assigned_admin_id, drop column if exists closes_at")
    op.execute("alter table public.rfqs drop constraint if exists rfqs_rfq_type_check")
    op.execute("alter table public.rfqs add constraint rfqs_rfq_type_check check (rfq_type in ('private','public'))")
