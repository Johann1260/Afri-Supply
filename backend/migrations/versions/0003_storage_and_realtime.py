"""Supabase Storage (buckets) et Realtime (canaux privés par utilisateur).

Storage — trois buckets, écrits uniquement par l'API (clé service_role) :
  * product-images (public, 5 Mo, images)
  * blog-media (public, 50 Mo, images / vidéos / documents)
  * company-documents (privé, 10 Mo, PDF / images) — pièces KYC, lues par URL signée
  Aucune politique sur storage.objects pour anon/authenticated : un client ne peut ni
  écrire ni lister ; les buckets publics restent lisibles par leur URL publique.

Realtime — l'API diffuse (Broadcast) sur le canal privé « user:<id> ». Un navigateur ne peut
s'abonner qu'au sien : son jeton Realtime (émis par l'API) porte sub = id utilisateur.

Ces schémas n'existent que sur Supabase : hors Supabase (PGlite, Postgres nu) la migration
ne fait rien, pour que les tests locaux gardent le même historique de révisions.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-03
"""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

_IMAGES = "array['image/jpeg','image/png','image/webp','image/gif']"
_MEDIA = ("array['image/jpeg','image/png','image/webp','image/gif','video/mp4','video/webm','video/quicktime',"
          "'application/pdf','application/msword',"
          "'application/vnd.openxmlformats-officedocument.wordprocessingml.document',"
          "'application/vnd.ms-excel','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet']")
_DOCS = "array['application/pdf','image/jpeg','image/png']"


def upgrade() -> None:
    op.execute(f"""
    do $$
    begin
      if to_regclass('storage.buckets') is not null then
        insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types) values
          ('product-images',    'product-images',    true,  5242880,  {_IMAGES}),
          ('blog-media',        'blog-media',        true,  52428800, {_MEDIA}),
          ('company-documents', 'company-documents', false, 10485760, {_DOCS})
        on conflict (id) do update set public = excluded.public,
          file_size_limit = excluded.file_size_limit, allowed_mime_types = excluded.allowed_mime_types;
      end if;

      if to_regclass('realtime.messages') is not null then
        drop policy if exists "afrisupply: own user channel" on realtime.messages;
        create policy "afrisupply: own user channel" on realtime.messages
          for select to authenticated
          using (
            realtime.messages.extension = 'broadcast'
            and (select realtime.topic()) = 'user:' || (select auth.jwt() ->> 'sub')
          );
      end if;
    end $$;
    """)


def downgrade() -> None:
    # Les buckets ne sont pas supprimés : ils peuvent contenir des fichiers.
    op.execute("""
    do $$
    begin
      if to_regclass('realtime.messages') is not null then
        drop policy if exists "afrisupply: own user channel" on realtime.messages;
      end if;
    end $$;
    """)
