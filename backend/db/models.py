"""Modèles ORM — miroir de db/schema.sql.

schema.sql (via la migration Alembic 0001) reste la source de vérité pour les contraintes
CHECK, les index partiels et la RLS. Ces classes servent aux requêtes ; elles ne déclarent
que ce dont le code a besoin (types, clés, valeurs par défaut serveur).
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import (
    ARRAY, Computed, Date, DateTime, ForeignKey, Numeric, SmallInteger, Text, text,
)
from sqlalchemy.dialects.postgresql import CITEXT, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

NOW = text("now()")
UUID_PK = dict(primary_key=True, server_default=text("gen_random_uuid()"))
EMPTY_TEXT_ARRAY = text("'{}'::text[]")


class Base(DeclarativeBase):
    type_annotation_map = {
        uuid.UUID: UUID(as_uuid=True),
        datetime: DateTime(timezone=True),
        date: Date,
        Decimal: Numeric(14, 2),
        dict[str, Any]: JSONB,
        list[str]: ARRAY(Text),
        str: Text,
    }


def _fk(target: str, ondelete: str | None = None):
    return ForeignKey(target, ondelete=ondelete)


# ── Utilisateurs ─────────────────────────────────────────────────────────────
class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    email: Mapped[str] = mapped_column(CITEXT, unique=True)
    password_hash: Mapped[Optional[str]]
    full_name: Mapped[str]
    company_name: Mapped[Optional[str]]
    phone: Mapped[Optional[str]]
    country: Mapped[Optional[str]]
    city: Mapped[Optional[str]]
    user_type: Mapped[str]
    admin_role: Mapped[Optional[str]]
    account_status: Mapped[str] = mapped_column(server_default=text("'pending_email'"))
    anonymous_id: Mapped[str] = mapped_column(unique=True)
    email_verified: Mapped[bool] = mapped_column(server_default=text("false"))
    email_verification_token: Mapped[Optional[str]]
    email_verification_expires: Mapped[Optional[datetime]]
    password_reset_token: Mapped[Optional[str]]
    password_reset_expires: Mapped[Optional[datetime]]
    must_change_password: Mapped[bool] = mapped_column(server_default=text("false"))
    token_invalidated_at: Mapped[Optional[datetime]]
    pending_email: Mapped[Optional[str]] = mapped_column(CITEXT)
    email_change_token: Mapped[Optional[str]]
    email_change_at: Mapped[Optional[datetime]]
    company_documents: Mapped[list[str]] = mapped_column(server_default=EMPTY_TEXT_ARRAY)
    documents_submitted_at: Mapped[Optional[datetime]]
    admin_badges: Mapped[list[str]] = mapped_column(server_default=EMPTY_TEXT_ARRAY)
    nui: Mapped[Optional[str]]                  # migration 0002
    rc_number: Mapped[Optional[str]]            # migration 0002
    notification_prefs: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))  # 0013
    payout_details: Mapped[Optional[dict[str, Any]]]  # migration 0005 : où verser le fournisseur
    vat_registered: Mapped[bool] = mapped_column(server_default=text("false"))  # migration 0005
    phone_verified: Mapped[bool] = mapped_column(server_default=text("false"))  # migration 0007
    failed_logins: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    locked_until: Mapped[Optional[datetime]]
    kyc_note: Mapped[Optional[str]]
    product_families: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)),
                                                               server_default=text("'{}'::uuid[]"))
    capacity: Mapped[Optional[str]]                    # 0016 (F1.3)
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    updated_at: Mapped[datetime] = mapped_column(server_default=NOW)
    deleted_at: Mapped[Optional[datetime]]


# ── Catalogue ────────────────────────────────────────────────────────────────
class Category(Base):
    __tablename__ = "categories"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    name: Mapped[str] = mapped_column(unique=True)
    name_en: Mapped[Optional[str]]
    icon: Mapped[Optional[str]]
    description: Mapped[Optional[str]]
    description_en: Mapped[Optional[str]]                                   # migration 0018
    image_url: Mapped[Optional[str]]                                        # migration 0015
    commission_rate: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))  # migration 0005
    attributes: Mapped[list[str]] = mapped_column(server_default=EMPTY_TEXT_ARRAY)  # 0016 (A6.5)
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)


class Product(Base):
    __tablename__ = "products"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    supplier_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "RESTRICT"))
    category_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("categories.id", "SET NULL"))
    name: Mapped[str]
    name_en: Mapped[Optional[str]]
    description: Mapped[str] = mapped_column(server_default=text("''"))
    description_en: Mapped[Optional[str]]
    price: Mapped[Decimal]
    unit: Mapped[str] = mapped_column(server_default=text("'unité'"))
    min_order_quantity: Mapped[int] = mapped_column(server_default=text("1"))
    stock_quantity: Mapped[int] = mapped_column(server_default=text("0"))
    specifications: Mapped[Optional[dict[str, Any]]]
    images: Mapped[list[str]] = mapped_column(server_default=EMPTY_TEXT_ARRAY)
    is_available: Mapped[bool] = mapped_column(server_default=text("true"))
    is_approved: Mapped[bool] = mapped_column(server_default=text("false"))
    rating: Mapped[Decimal] = mapped_column(Numeric(3, 2), server_default=text("0"))
    rating_sum: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=text("0"))
    review_count: Mapped[int] = mapped_column(server_default=text("0"))
    lead_time_days: Mapped[int] = mapped_column(SmallInteger, server_default=text("3"))  # migration 0005
    # migration 0008
    price_tiers: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    norms: Mapped[Optional[str]]
    documents: Mapped[list[str]] = mapped_column(server_default=EMPTY_TEXT_ARRAY)
    # migration 0019 : [{url, poster, duration}]
    videos: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    promo_price: Mapped[Optional[Decimal]]
    promo_starts_at: Mapped[Optional[datetime]]
    promo_ends_at: Mapped[Optional[datetime]]
    reject_reason: Mapped[Optional[str]]
    is_hidden: Mapped[bool] = mapped_column(server_default=text("false"))
    reference_price: Mapped[Optional[Decimal]]         # 0016 : prix avant une hausse récente (F3.2)
    price_raised_at: Mapped[Optional[datetime]]
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    updated_at: Mapped[datetime] = mapped_column(server_default=NOW)


class Favorite(Base):
    __tablename__ = "favorites"
    user_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "CASCADE"), primary_key=True)
    product_id: Mapped[uuid.UUID] = mapped_column(_fk("products.id", "CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)


class ProductView(Base):
    __tablename__ = "product_views"
    user_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "CASCADE"), primary_key=True)
    product_id: Mapped[uuid.UUID] = mapped_column(_fk("products.id", "CASCADE"), primary_key=True)
    viewed_at: Mapped[datetime] = mapped_column(server_default=NOW)


class Storefront(Base):
    __tablename__ = "storefronts"
    supplier_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "CASCADE"), primary_key=True)
    slug: Mapped[str] = mapped_column(unique=True)
    headline: Mapped[Optional[str]]
    headline_en: Mapped[Optional[str]]
    about: Mapped[Optional[str]]
    about_en: Mapped[Optional[str]]
    banner_image: Mapped[Optional[str]]
    logo: Mapped[Optional[str]]
    specialties: Mapped[list[str]] = mapped_column(server_default=EMPTY_TEXT_ARRAY)
    certifications: Mapped[list[str]] = mapped_column(server_default=EMPTY_TEXT_ARRAY)
    year_established: Mapped[Optional[int]]
    employee_count: Mapped[Optional[str]]
    annual_revenue: Mapped[Optional[str]]
    export_countries: Mapped[list[str]] = mapped_column(server_default=EMPTY_TEXT_ARRAY)
    social_links: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))
    updated_at: Mapped[datetime] = mapped_column(server_default=NOW)


class CartItem(Base):
    __tablename__ = "cart_items"
    user_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "CASCADE"), primary_key=True)
    product_id: Mapped[uuid.UUID] = mapped_column(_fk("products.id", "CASCADE"), primary_key=True)
    quantity: Mapped[int]
    added_at: Mapped[datetime] = mapped_column(server_default=NOW)
    reserved_price: Mapped[Optional[Decimal]]          # 0016 : prix réservé 24 h (B2.5)


# ── Paiements & commandes ────────────────────────────────────────────────────
class PaymentTransaction(Base):
    __tablename__ = "payment_transactions"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    user_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "RESTRICT"))
    payment_type: Mapped[str]
    status: Mapped[str]
    amount_xaf: Mapped[Decimal]
    amount_usd: Mapped[Optional[Decimal]]
    amount_cents: Mapped[Optional[int]]
    currency: Mapped[str] = mapped_column(server_default=text("'XAF'"))
    session_id: Mapped[Optional[str]] = mapped_column(unique=True)
    phone_number: Mapped[Optional[str]]
    network: Mapped[Optional[str]]
    cart_snapshot: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    # Frais de livraison figés au paiement : {supplier_id: "montant"} (migration 0004)
    delivery_quote: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))
    trade_assurance: Mapped[bool] = mapped_column(server_default=text("false"))
    shipping_address: Mapped[Optional[str]]
    shipping_city: Mapped[Optional[str]]
    shipping_country: Mapped[Optional[str]]
    notes: Mapped[Optional[str]]
    confirmed_by: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("users.id"))
    provider_reference: Mapped[Optional[str]]   # migration 0006 : référence Notch Pay
    expires_at: Mapped[Optional[datetime]]      # virement : réservation de stock jusqu'à
    stock_reserved: Mapped[bool] = mapped_column(server_default=text("false"))
    delivery_date: Mapped[Optional[date]]       # migration 0013 : créneau souhaité
    delivery_window: Mapped[Optional[str]]
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    paid_at: Mapped[Optional[datetime]]
    completed_at: Mapped[Optional[datetime]]


class DeliveryRate(Base):
    """Tarif de livraison d'un fournisseur pour une ville ('*' = autres villes)."""
    __tablename__ = "delivery_rates"
    supplier_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "CASCADE"), primary_key=True)
    city: Mapped[str] = mapped_column(primary_key=True)
    fee: Mapped[Decimal]
    lead_days: Mapped[Optional[int]] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    updated_at: Mapped[datetime] = mapped_column(server_default=NOW)


class Refund(Base):
    """Somme due à un acheteur ; soldée par un admin avec la référence de l'opération."""
    __tablename__ = "refunds"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    payment_transaction_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("payment_transactions.id"))
    order_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("orders.id", "SET NULL"))
    buyer_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "RESTRICT"))
    amount: Mapped[Decimal]
    reason: Mapped[str]
    details: Mapped[str] = mapped_column(server_default=text("''"))
    status: Mapped[str] = mapped_column(server_default=text("'pending'"))
    method: Mapped[Optional[str]]
    reference: Mapped[Optional[str]]
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    completed_at: Mapped[Optional[datetime]]
    completed_by: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("users.id"))


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    order_number: Mapped[str] = mapped_column(unique=True)
    buyer_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "RESTRICT"))
    supplier_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "RESTRICT"))
    payment_transaction_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("payment_transactions.id"))
    rfq_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("rfqs.id", "SET NULL"))
    status: Mapped[str] = mapped_column(server_default=text("'pending'"))
    payment_status: Mapped[str] = mapped_column(server_default=text("'pending'"))
    payment_method: Mapped[Optional[str]]
    subtotal: Mapped[Decimal]
    delivery_fee: Mapped[Decimal] = mapped_column(server_default=text("0"))
    total: Mapped[Decimal]
    trade_assurance: Mapped[bool] = mapped_column(server_default=text("false"))
    ta_status: Mapped[Optional[str]]
    shipping_address: Mapped[Optional[str]]
    shipping_city: Mapped[Optional[str]]
    shipping_country: Mapped[Optional[str]]
    notes: Mapped[Optional[str]]
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    updated_at: Mapped[datetime] = mapped_column(server_default=NOW)
    shipped_at: Mapped[Optional[datetime]]
    delivered_at: Mapped[Optional[datetime]]
    completed_at: Mapped[Optional[datetime]]
    # migration 0005 : commission figée, acceptation, expédition, réception, annulation
    commission_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), server_default=text("0"))
    commission_amount: Mapped[Decimal] = mapped_column(server_default=text("0"))
    accepted_at: Mapped[Optional[datetime]]
    ship_by: Mapped[Optional[datetime]]
    late_alerted_at: Mapped[Optional[datetime]]
    carrier: Mapped[Optional[str]]
    tracking_number: Mapped[Optional[str]]
    delivery_code: Mapped[Optional[str]]
    delivery_code_attempts: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    delivery_proof: Mapped[Optional[str]]
    reception_status: Mapped[Optional[str]]
    reception_note: Mapped[Optional[str]]
    received_at: Mapped[Optional[datetime]]
    cancel_reason: Mapped[Optional[str]]
    cancelled_by: Mapped[Optional[str]]
    cancelled_at: Mapped[Optional[datetime]]
    refunded_amount: Mapped[Decimal] = mapped_column(server_default=text("0"))
    delivery_date: Mapped[Optional[date]]       # migration 0013
    delivery_window: Mapped[Optional[str]]
    prepared_at: Mapped[Optional[datetime]]

    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order", lazy="selectin", order_by="OrderItem.product_name")


class OrderItem(Base):
    __tablename__ = "order_items"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    order_id: Mapped[uuid.UUID] = mapped_column(_fk("orders.id", "CASCADE"))
    product_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("products.id", "SET NULL"))
    product_name: Mapped[str]
    product_image: Mapped[Optional[str]]
    unit: Mapped[str] = mapped_column(server_default=text("''"))
    quantity: Mapped[int]
    price: Mapped[Decimal]
    subtotal: Mapped[Decimal] = mapped_column(Computed("price * quantity"))

    order: Mapped[Order] = relationship(back_populates="items")


class OrderTracking(Base):
    __tablename__ = "order_tracking"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    order_id: Mapped[uuid.UUID] = mapped_column(_fk("orders.id", "CASCADE"))
    status: Mapped[str]
    description: Mapped[str]
    location: Mapped[Optional[str]]
    actor_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)


class TradeAssurance(Base):
    __tablename__ = "trade_assurance"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    order_id: Mapped[uuid.UUID] = mapped_column(_fk("orders.id", "RESTRICT"), unique=True)
    buyer_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id"))
    supplier_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id"))
    amount: Mapped[Decimal]
    currency: Mapped[str] = mapped_column(server_default=text("'XAF'"))
    status: Mapped[str] = mapped_column(server_default=text("'held'"))
    buyer_confirmed: Mapped[bool] = mapped_column(server_default=text("false"))
    auto_released: Mapped[bool] = mapped_column(server_default=text("false"))
    hold_until: Mapped[datetime]
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    released_at: Mapped[Optional[datetime]]


class Dispute(Base):
    __tablename__ = "disputes"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    ta_id: Mapped[uuid.UUID] = mapped_column(_fk("trade_assurance.id", "RESTRICT"))
    order_id: Mapped[uuid.UUID] = mapped_column(_fk("orders.id", "RESTRICT"))
    buyer_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id"))
    supplier_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id"))
    reason: Mapped[str]
    description: Mapped[str]
    status: Mapped[str] = mapped_column(server_default=text("'open'"))
    resolution: Mapped[Optional[str]]
    resolved_by: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("users.id"))
    decision: Mapped[Optional[str]]             # migration 0005
    refund_amount: Mapped[Optional[Decimal]]
    admin_note: Mapped[Optional[str]]
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    resolved_at: Mapped[Optional[datetime]]


class DisputeMessage(Base):
    """Fil de médiation à trois : acheteur, fournisseur, administrateur (migration 0012)."""
    __tablename__ = "dispute_messages"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    dispute_id: Mapped[uuid.UUID] = mapped_column(_fk("disputes.id", "CASCADE"))
    author_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("users.id", "SET NULL"))
    author_role: Mapped[str]
    content: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)


class ReconciliationNote(Base):
    """Écart de rapprochement marqué résolu, avec l'explication (migration 0012)."""
    __tablename__ = "reconciliation_notes"
    key: Mapped[str] = mapped_column(primary_key=True)
    note: Mapped[str]
    resolved_by: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("users.id", "SET NULL"))
    resolved_at: Mapped[datetime] = mapped_column(server_default=NOW)


class PlatformSetting(Base):
    """Réglage modifiable par l'administration (migration 0005)."""
    __tablename__ = "platform_settings"
    key: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(server_default=NOW)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("users.id", "SET NULL"))


class PayoutBatch(Base):
    """Lot de reversements : préparé par un admin, approuvé par un autre (migration 0005)."""
    __tablename__ = "payout_batches"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    status: Mapped[str] = mapped_column(server_default=text("'draft'"))
    total: Mapped[Decimal] = mapped_column(server_default=text("0"))
    created_by: Mapped[uuid.UUID] = mapped_column(_fk("users.id"))
    approved_by: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("users.id"))
    paid_by: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("users.id"))
    reference: Mapped[Optional[str]]
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    approved_at: Mapped[Optional[datetime]]
    paid_at: Mapped[Optional[datetime]]


class Payout(Base):
    """Somme due à un fournisseur pour une commande dont le séquestre est libéré (migration 0005)."""
    __tablename__ = "payouts"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    supplier_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "RESTRICT"))
    order_id: Mapped[uuid.UUID] = mapped_column(_fk("orders.id", "RESTRICT"), unique=True)
    gross: Mapped[Decimal]
    commission: Mapped[Decimal]
    net: Mapped[Decimal]
    status: Mapped[str] = mapped_column(server_default=text("'due'"))
    batch_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("payout_batches.id", "SET NULL"))
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    paid_at: Mapped[Optional[datetime]]


class Review(Base):
    __tablename__ = "reviews"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    product_id: Mapped[uuid.UUID] = mapped_column(_fk("products.id", "CASCADE"))
    order_id: Mapped[uuid.UUID] = mapped_column(_fk("orders.id", "CASCADE"))
    supplier_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id"))
    user_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "CASCADE"))
    rating: Mapped[Decimal] = mapped_column(Numeric(2, 1))
    comment: Mapped[str] = mapped_column(server_default=text("''"))
    criteria: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))  # migration 0008
    supplier_reply: Mapped[Optional[str]]
    replied_at: Mapped[Optional[datetime]]
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)


class ProductReport(Base):
    __tablename__ = "product_reports"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    product_id: Mapped[uuid.UUID] = mapped_column(_fk("products.id", "CASCADE"))
    reporter_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "CASCADE"))
    reason: Mapped[str]
    details: Mapped[str] = mapped_column(server_default=text("''"))
    status: Mapped[str] = mapped_column(server_default=text("'open'"))
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    handled_by: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("users.id"))
    handled_at: Mapped[Optional[datetime]]


class SupplierRating(Base):
    """Note globale d'un fournisseur par un acheteur (migration 0002)."""
    __tablename__ = "supplier_ratings"
    supplier_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "CASCADE"), primary_key=True)
    buyer_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "CASCADE"), primary_key=True)
    rating: Mapped[Decimal] = mapped_column(Numeric(2, 1))
    comment: Mapped[str] = mapped_column(server_default=text("''"))
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    updated_at: Mapped[datetime] = mapped_column(server_default=NOW)


# ── RFQ & devis ──────────────────────────────────────────────────────────────
class RFQ(Base):
    __tablename__ = "rfqs"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    rfq_number: Mapped[str] = mapped_column(unique=True)
    rfq_type: Mapped[str]
    buyer_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "RESTRICT"))
    product_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("products.id", "SET NULL"))
    product_name: Mapped[Optional[str]]
    supplier_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("users.id"))
    title: Mapped[Optional[str]]
    description: Mapped[Optional[str]]
    category_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("categories.id", "SET NULL"))
    quantity: Mapped[int]
    unit: Mapped[str] = mapped_column(server_default=text("'unité'"))
    target_price: Mapped[Optional[Decimal]]
    delivery_location: Mapped[str]
    delivery_deadline: Mapped[Optional[date]]
    specifications: Mapped[Optional[str]]
    notes: Mapped[Optional[str]]
    attachments: Mapped[list[str]] = mapped_column(server_default=EMPTY_TEXT_ARRAY)
    status: Mapped[str] = mapped_column(server_default=text("'open'"))
    quote_count: Mapped[int] = mapped_column(server_default=text("0"))
    best_price: Mapped[Optional[Decimal]]
    accepted_quotation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        _fk("quotations.id", "SET NULL"))
    mode: Mapped[str] = mapped_column(server_default=text("'standard'"))   # migration 0008
    sourcing_status: Mapped[Optional[str]]
    assigned_admin_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("users.id", "SET NULL"))
    closes_at: Mapped[Optional[datetime]]
    sourcing_call_at: Mapped[Optional[datetime]]            # migration 0012
    sourcing_recommendation: Mapped[Optional[str]]
    recommendation_published_at: Mapped[Optional[datetime]]
    attachments_approved: Mapped[bool] = mapped_column(server_default=text("false"))  # 0016 (B5.5)
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    updated_at: Mapped[datetime] = mapped_column(server_default=NOW)


class Quotation(Base):
    __tablename__ = "quotations"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    rfq_id: Mapped[uuid.UUID] = mapped_column(_fk("rfqs.id", "CASCADE"))
    supplier_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id"))
    unit_price: Mapped[Decimal]
    quantity: Mapped[int]
    total_price: Mapped[Decimal] = mapped_column(Computed("round(unit_price * quantity, 2)"))
    currency: Mapped[str] = mapped_column(server_default=text("'XAF'"))
    delivery_time_days: Mapped[int]
    validity_days: Mapped[int] = mapped_column(server_default=text("30"))
    moq: Mapped[Optional[int]]
    conditions: Mapped[Optional[str]]
    notes: Mapped[Optional[str]]
    status: Mapped[str] = mapped_column(server_default=text("'pending'"))
    reject_reason: Mapped[Optional[str]]
    delivery_fee: Mapped[Decimal] = mapped_column(server_default=text("0"))  # migration 0008
    admin_note: Mapped[Optional[str]]                  # 0016 (A3.8)
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    updated_at: Mapped[datetime] = mapped_column(server_default=NOW)


class RFQLot(Base):
    __tablename__ = "rfq_lots"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    rfq_id: Mapped[uuid.UUID] = mapped_column(_fk("rfqs.id", "CASCADE"))
    position: Mapped[int] = mapped_column(SmallInteger)
    title: Mapped[str]
    quantity: Mapped[int]
    unit: Mapped[str] = mapped_column(server_default=text("'unité'"))
    specifications: Mapped[Optional[str]]
    target_price: Mapped[Optional[Decimal]]
    grade: Mapped[Optional[str]]                       # 0016 (B5.3)
    certificates: Mapped[list[str]] = mapped_column(server_default=EMPTY_TEXT_ARRAY)
    lot_group: Mapped[Optional[str]]                   # 0017 : nom du lot qui regroupe ce produit


class RFQInvitation(Base):
    __tablename__ = "rfq_invitations"
    rfq_id: Mapped[uuid.UUID] = mapped_column(_fk("rfqs.id", "CASCADE"), primary_key=True)
    supplier_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    declined_at: Mapped[Optional[datetime]]
    decline_reason: Mapped[Optional[str]]
    reminded_at: Mapped[Optional[datetime]]   # migration 0010 : relance J+2


class RFQQuestion(Base):
    __tablename__ = "rfq_questions"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    rfq_id: Mapped[uuid.UUID] = mapped_column(_fk("rfqs.id", "CASCADE"))
    supplier_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "CASCADE"))
    question: Mapped[str]
    answer: Mapped[Optional[str]]
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    answered_at: Mapped[Optional[datetime]]


class QuotationLine(Base):
    __tablename__ = "quotation_lines"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    quotation_id: Mapped[uuid.UUID] = mapped_column(_fk("quotations.id", "CASCADE"))
    lot_id: Mapped[uuid.UUID] = mapped_column(_fk("rfq_lots.id", "CASCADE"))
    unit_price: Mapped[Decimal]
    quantity: Mapped[int]
    compliant: Mapped[bool] = mapped_column(server_default=text("true"))
    note: Mapped[Optional[str]]
    awarded: Mapped[bool] = mapped_column(server_default=text("false"))


# ── Messagerie & notifications ───────────────────────────────────────────────
class Message(Base):
    __tablename__ = "messages"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    sender_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("users.id", "SET NULL"))
    receiver_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "CASCADE"))
    product_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("products.id", "SET NULL"))
    content: Mapped[str]
    is_read: Mapped[bool] = mapped_column(server_default=text("false"))
    is_system: Mapped[bool] = mapped_column(server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    attachment: Mapped[Optional[str]]        # migration 0011 : référence privée du stockage
    attachment_name: Mapped[Optional[str]]
    order_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("orders.id", "SET NULL"))  # 0016 (B8.1)
    rfq_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("rfqs.id", "SET NULL"))


class ConversationFlag(Base):
    """Conversation marquée « résolu » par un utilisateur ; un message plus récent la rouvre."""
    __tablename__ = "conversation_flags"
    user_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "CASCADE"), primary_key=True)
    partner_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "CASCADE"), primary_key=True)
    resolved_at: Mapped[datetime] = mapped_column(server_default=NOW)


class BypassAttempt(Base):
    __tablename__ = "bypass_attempts"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    user_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "CASCADE"))
    target_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("users.id", "SET NULL"))
    original_content: Mapped[str]
    reason: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    user_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "CASCADE"))
    type: Mapped[str]
    title: Mapped[str]
    message: Mapped[str]
    related_id: Mapped[Optional[uuid.UUID]]
    is_read: Mapped[bool] = mapped_column(server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)


# ── Contenu éditorial ────────────────────────────────────────────────────────
class Actualite(Base):
    __tablename__ = "actualites"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    slug: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str]
    content: Mapped[str]
    excerpt: Mapped[Optional[str]]
    image_url: Mapped[Optional[str]]
    tags: Mapped[list[str]] = mapped_column(server_default=EMPTY_TEXT_ARRAY)
    category: Mapped[Optional[str]]
    media: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    author_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("users.id", "SET NULL"))
    is_published: Mapped[bool] = mapped_column(server_default=text("false"))
    published_at: Mapped[Optional[datetime]]
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    updated_at: Mapped[datetime] = mapped_column(server_default=NOW)


class BlogPost(Base):
    __tablename__ = "blog_posts"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    title: Mapped[str]
    title_en: Mapped[Optional[str]]
    content: Mapped[str]
    content_en: Mapped[Optional[str]]
    excerpt: Mapped[Optional[str]]
    cover_image: Mapped[Optional[str]]
    tags: Mapped[list[str]] = mapped_column(server_default=EMPTY_TEXT_ARRAY)
    author_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("users.id", "SET NULL"))
    is_published: Mapped[bool] = mapped_column(server_default=text("false"))
    views: Mapped[int] = mapped_column(server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    updated_at: Mapped[datetime] = mapped_column(server_default=NOW)


# ── Admin & OTP ──────────────────────────────────────────────────────────────
class AdminLog(Base):
    __tablename__ = "admin_logs"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    admin_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("users.id", "SET NULL"))
    admin_name: Mapped[str]
    action: Mapped[str]
    target_type: Mapped[Optional[str]]
    target_id: Mapped[Optional[str]]
    detail: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)


class OtpCode(Base):
    __tablename__ = "otp_codes"
    user_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "CASCADE"), primary_key=True)
    purpose: Mapped[str] = mapped_column(primary_key=True)
    code_hash: Mapped[str]
    attempts: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    expires_at: Mapped[datetime]


class Address(Base):
    """Carnet d'adresses de livraison de l'acheteur (migration 0013)."""
    __tablename__ = "addresses"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    user_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "CASCADE"))
    label: Mapped[str]
    address: Mapped[str]
    city: Mapped[str]
    country: Mapped[str] = mapped_column(server_default=text("'Cameroun'"))
    contact_phone: Mapped[Optional[str]]
    is_default: Mapped[bool] = mapped_column(server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)


class TradeDocument(Base):
    """Certificat ou fiche joint à un devis ou à une commande, stocké en privé (migration 0013)."""
    __tablename__ = "trade_documents"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    quotation_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("quotations.id", "CASCADE"))
    order_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("orders.id", "CASCADE"))
    uploader_id: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("users.id", "SET NULL"))
    kind: Mapped[str] = mapped_column(server_default=text("'certificate'"))
    ref: Mapped[str]
    name: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)


class ContentReport(Base):
    """Signalement d'un message ou d'un avis (0016, U.19) ; les produits ont product_reports."""
    __tablename__ = "content_reports"
    id: Mapped[uuid.UUID] = mapped_column(**UUID_PK)
    kind: Mapped[str]
    target_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    reporter_id: Mapped[uuid.UUID] = mapped_column(_fk("users.id", "CASCADE"))
    reason: Mapped[str]
    details: Mapped[str] = mapped_column(server_default=text("''"))
    status: Mapped[str] = mapped_column(server_default=text("'open'"))
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    handled_by: Mapped[Optional[uuid.UUID]] = mapped_column(_fk("users.id"))
    handled_at: Mapped[Optional[datetime]]
