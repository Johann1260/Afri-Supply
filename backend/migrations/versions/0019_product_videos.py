"""Vidéos produits : colonne products.videos et bucket public product-videos.

  * products.videos : liste JSON de {url, poster, duration} (3 au plus, contrôlé par l'API).
  * product-videos : bucket public, 50 Mo, MP4 / WebM / MOV. Le navigateur y envoie le fichier par une
    URL signée émise par l'API (une vidéo dépasse la taille de requête de l'API).
Le bucket n'existe que sur Supabase : ailleurs (PGlite, Postgres nu) seule la colonne est ajoutée.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-11
"""
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("alter table public.products add column if not exists videos jsonb not null default '[]'::jsonb")
    op.execute("""
    do $$
    begin
      if to_regclass('storage.buckets') is not null then
        insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types) values
          ('product-videos', 'product-videos', true, 52428800, array['video/mp4','video/webm','video/quicktime'])
        on conflict (id) do update set public = excluded.public,
          file_size_limit = excluded.file_size_limit, allowed_mime_types = excluded.allowed_mime_types;
      end if;
    end $$;
    """)


def downgrade() -> None:
    op.execute("alter table public.products drop column if exists videos")
