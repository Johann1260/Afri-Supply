"""Codes SMS : autoriser l'objet 'verify_phone' dans otp_codes.

Sans cela, l'inscription par téléphone échoue dès que Redis est indisponible
(les codes sont alors enregistrés en base).

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-04
"""
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

_ALL = "('verify_email','verify_phone','change_email','reset_password','login_2fa','order_confirm')"
_OLD = "('verify_email','change_email','reset_password','login_2fa','order_confirm')"


def upgrade() -> None:
    op.execute("alter table public.otp_codes drop constraint if exists otp_codes_purpose_check")
    op.execute(f"alter table public.otp_codes add constraint otp_codes_purpose_check check (purpose in {_ALL})")


def downgrade() -> None:
    op.execute("delete from public.otp_codes where purpose = 'verify_phone'")
    op.execute("alter table public.otp_codes drop constraint if exists otp_codes_purpose_check")
    op.execute(f"alter table public.otp_codes add constraint otp_codes_purpose_check check (purpose in {_OLD})")
