-- =============================================================================
-- AfriSupply — schéma PostgreSQL (cible : Supabase)
-- Instantané exécuté par la migration Alembic 0001 : ne pas modifier.
-- Les évolutions suivantes sont dans migrations/versions/ (0002 : users.nui/rc_number,
-- table supplier_ratings).
-- Dérivé de backend/models/ ET des documents réellement écrits par les routers
-- (les modèles Pydantic ne décrivent qu'une partie des champs stockés).
--
-- Principes
--  * Clés : uuid. Les ids Mongo existants sont déjà des uuid4 → conservés tels quels.
--  * Dates : timestamptz (Mongo stockait des chaînes ISO).
--  * Montants : numeric(14,2) en XAF, jamais float.
--  * Statuts : text + CHECK (plus simple à faire évoluer qu'un ENUM).
--  * Tableaux Mongo devenus tables : favoris, produits vus, panier, lignes de commande.
--  * Noms dénormalisés supprimés quand ils sont dérivables de l'id
--    (buyer_name / supplier_name = identifiant anonyme calculé à la lecture).
--    Les instantanés historiques restent (nom/prix d'un produit dans une commande).
--
-- Sécurité (RLS)
--  * Le backend FastAPI se connecte avec un rôle qui contourne la RLS (postgres /
--    service_role) : c'est lui qui applique les règles métier, comme aujourd'hui.
--  * La RLS est une seconde barrière pour ce que le navigateur atteint directement
--    (Realtime, Storage, PostgREST). Par défaut : RIEN pour anon/authenticated.
--    Seules quelques tables ont une politique SELECT « mes lignes » pour Realtime.
--  * auth.uid() = claim `sub` du JWT. Le backend devra signer ses jetons avec le
--    secret JWT du projet Supabase, `sub` = users.id, `role` = 'authenticated'.
-- =============================================================================

create extension if not exists pgcrypto;   -- gen_random_uuid()
create extension if not exists pg_trgm;    -- recherche ILIKE indexée
create extension if not exists citext;     -- emails insensibles à la casse

-- auth.uid() existe sur Supabase. Hors Supabase (CI, Postgres local), on crée un
-- équivalent qui lit le même réglage, pour que les politiques s'installent partout.
do $$
begin
  if not exists (select 1 from pg_proc p join pg_namespace n on n.oid = p.pronamespace
                 where n.nspname = 'auth' and p.proname = 'uid') then
    create schema if not exists auth;
    execute $f$
      create function auth.uid() returns uuid language sql stable as
      'select nullif(current_setting(''request.jwt.claim.sub'', true), '''')::uuid'
    $f$;
  end if;
  if not exists (select 1 from pg_roles where rolname = 'anon') then
    create role anon nologin;
  end if;
  if not exists (select 1 from pg_roles where rolname = 'authenticated') then
    create role authenticated nologin;
  end if;
end $$;

-- Mise à jour automatique de updated_at
create or replace function public.set_updated_at() returns trigger language plpgsql as $$
begin
  new.updated_at := now();
  return new;
end $$;

-- =============================================================================
-- Utilisateurs
-- =============================================================================
create table public.users (
  id                         uuid primary key default gen_random_uuid(),
  email                      citext not null unique,
  password_hash              text,                       -- null après suppression (soft-delete)
  full_name                  text not null check (char_length(full_name) between 1 and 200),
  company_name               text,
  phone                      text,
  country                    text,
  city                       text,
  user_type                  text not null check (user_type in ('buyer','supplier','admin')),
  admin_role                 text check (admin_role in ('superadmin','moderator','support','finance')),
  account_status             text not null default 'pending_email' check (account_status in
                               ('pending_email','pending_review','active','inactive','suspended',
                                'banned','rejected','deleted')),
  anonymous_id               text not null unique,       -- « Partenaire-XXXXXX »
  email_verified             boolean not null default false,
  email_verification_token   text unique,
  email_verification_expires timestamptz,
  password_reset_token       text unique,
  password_reset_expires     timestamptz,
  must_change_password       boolean not null default false,
  token_invalidated_at       timestamptz,                -- jetons émis avant = révoqués
  pending_email              citext,
  email_change_token         text unique,
  email_change_at            timestamptz,
  company_documents          text[] not null default '{}', -- chemins Storage (bucket privé)
  documents_submitted_at     timestamptz,
  admin_badges               text[] not null default '{}', -- badges attribués à la main
  created_at                 timestamptz not null default now(),
  updated_at                 timestamptz not null default now(),
  deleted_at                 timestamptz,
  -- un admin a forcément un rôle ; les autres n'en ont pas (RBAC fail-closed)
  constraint users_admin_role_chk check ((user_type = 'admin') = (admin_role is not null))
);
create index users_type_status_idx on public.users (user_type, account_status);
create index users_company_trgm_idx on public.users using gin (company_name gin_trgm_ops);
create trigger users_updated_at before update on public.users
  for each row execute function public.set_updated_at();

-- =============================================================================
-- Catalogue
-- =============================================================================
create table public.categories (
  id          uuid primary key default gen_random_uuid(),
  name        text not null unique,
  name_en     text,
  icon        text,
  description text,
  created_at  timestamptz not null default now()
);

create table public.products (
  id                 uuid primary key default gen_random_uuid(),
  supplier_id        uuid not null references public.users(id) on delete restrict,
  category_id        uuid references public.categories(id) on delete set null,
  name               text not null check (char_length(name) between 1 and 300),
  name_en            text,
  description        text not null default '',
  description_en     text,
  price              numeric(14,2) not null check (price >= 0),
  unit               text not null default 'unité',
  min_order_quantity integer not null default 1 check (min_order_quantity >= 1),
  stock_quantity     integer not null default 0 check (stock_quantity >= 0), -- jamais négatif
  specifications     jsonb,
  images             text[] not null default '{}',     -- URLs Storage (bucket public)
  is_available       boolean not null default true,
  is_approved        boolean not null default false,
  rating             numeric(3,2) not null default 0 check (rating between 0 and 5),
  rating_sum         numeric(12,2) not null default 0,
  review_count       integer not null default 0 check (review_count >= 0),
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now()
);
create index products_supplier_idx on public.products (supplier_id);
create index products_category_idx on public.products (category_id);
-- catalogue public : approuvés + disponibles, triés par popularité / date
create index products_public_idx on public.products (rating desc, review_count desc)
  where is_approved and is_available;
create index products_public_recent_idx on public.products (created_at desc)
  where is_approved and is_available;
create index products_name_trgm_idx on public.products using gin (name gin_trgm_ops);
create trigger products_updated_at before update on public.products
  for each row execute function public.set_updated_at();

create table public.favorites (
  user_id    uuid not null references public.users(id) on delete cascade,
  product_id uuid not null references public.products(id) on delete cascade,
  created_at timestamptz not null default now(),
  primary key (user_id, product_id)
);
create index favorites_product_idx on public.favorites (product_id);

create table public.product_views (                    -- ex users.viewed_products
  user_id    uuid not null references public.users(id) on delete cascade,
  product_id uuid not null references public.products(id) on delete cascade,
  viewed_at  timestamptz not null default now(),
  primary key (user_id, product_id)
);
create index product_views_recent_idx on public.product_views (user_id, viewed_at desc);

create table public.storefronts (
  supplier_id      uuid primary key references public.users(id) on delete cascade,
  slug             text not null unique check (slug ~ '^[a-z0-9-]{1,50}$'),
  headline         text,
  headline_en      text,
  about            text,
  about_en         text,
  banner_image     text,
  logo             text,
  specialties      text[] not null default '{}',
  certifications   text[] not null default '{}',
  year_established integer check (year_established between 1800 and 2100),
  employee_count   text,
  annual_revenue   text,
  export_countries text[] not null default '{}',
  social_links     jsonb not null default '{}',
  updated_at       timestamptz not null default now()
);
create trigger storefronts_updated_at before update on public.storefronts
  for each row execute function public.set_updated_at();

-- =============================================================================
-- Panier
-- =============================================================================
create table public.cart_items (                       -- ex carts.items[]
  user_id    uuid not null references public.users(id) on delete cascade,
  product_id uuid not null references public.products(id) on delete cascade,
  quantity   integer not null check (quantity > 0),
  added_at   timestamptz not null default now(),
  primary key (user_id, product_id)
);

-- =============================================================================
-- Paiements
-- =============================================================================
create table public.payment_transactions (
  id               uuid primary key default gen_random_uuid(),
  user_id          uuid not null references public.users(id) on delete restrict,
  payment_type     text not null check (payment_type in ('stripe','mobile_money')),
  status           text not null check (status in
                     ('initiated','pending','paid','completed','failed','needs_review')),
  amount_xaf       numeric(14,2) not null check (amount_xaf > 0),
  amount_usd       numeric(14,2),
  amount_cents     integer,                            -- montant Stripe attendu
  currency         text not null default 'XAF',
  session_id       text unique,                        -- Stripe checkout session
  phone_number     text,                               -- Mobile Money
  network          text check (network in ('MTN','Orange','Airtel')),
  cart_snapshot    jsonb not null,                     -- panier figé au paiement (C1/C3)
  trade_assurance  boolean not null default false,
  shipping_address text,
  shipping_city    text,
  shipping_country text,
  notes            text,
  confirmed_by     uuid references public.users(id),   -- admin (MoMo)
  created_at       timestamptz not null default now(),
  paid_at          timestamptz,
  completed_at     timestamptz,
  constraint payment_stripe_chk check (payment_type <> 'stripe' or session_id is not null),
  constraint payment_momo_chk   check (payment_type <> 'mobile_money' or phone_number is not null)
);
create index payment_tx_user_idx on public.payment_transactions (user_id, created_at desc);
-- une seule transaction MoMo en attente par utilisateur (idempotence réseau instable)
create unique index payment_tx_one_pending_momo on public.payment_transactions (user_id)
  where payment_type = 'mobile_money' and status = 'pending';
create index payment_tx_pending_idx on public.payment_transactions (created_at)
  where status = 'pending';

-- =============================================================================
-- Commandes
-- =============================================================================
create table public.orders (
  id                     uuid primary key default gen_random_uuid(),
  order_number           text not null unique,         -- AS-YYYYMMDD-XXXXXXXX
  buyer_id               uuid not null references public.users(id) on delete restrict,
  supplier_id            uuid not null references public.users(id) on delete restrict,
  payment_transaction_id uuid references public.payment_transactions(id), -- ex tx.order_ids
  rfq_id                 uuid,                          -- FK ajoutée après rfqs
  status                 text not null default 'pending' check (status in
                           ('pending','confirmed','processing','quality_check','shipped',
                            'in_transit','delivered','completed','cancelled','disputed','refunded')),
  payment_status         text not null default 'pending' check (payment_status in
                           ('pending','paid','refunded')),
  payment_method         text check (payment_method in ('stripe','mobile_money','rfq')),
  subtotal               numeric(14,2) not null check (subtotal >= 0),
  delivery_fee           numeric(14,2) not null default 0 check (delivery_fee between 0 and 500000),
  total                  numeric(14,2) not null,
  trade_assurance        boolean not null default false,
  ta_status              text check (ta_status in ('held','released','disputed','refunded')),
  shipping_address       text,
  shipping_city          text,
  shipping_country       text,
  notes                  text,
  created_at             timestamptz not null default now(),
  updated_at             timestamptz not null default now(),
  shipped_at             timestamptz,
  delivered_at           timestamptz,
  completed_at           timestamptz,
  constraint orders_parties_chk check (buyer_id <> supplier_id),
  constraint orders_total_chk   check (total = subtotal + delivery_fee)
);
create index orders_buyer_idx on public.orders (buyer_id, created_at desc);
create index orders_supplier_idx on public.orders (supplier_id, created_at desc);
create index orders_status_idx on public.orders (status);
create index orders_payment_tx_idx on public.orders (payment_transaction_id);
create trigger orders_updated_at before update on public.orders
  for each row execute function public.set_updated_at();

create table public.order_items (                      -- ex orders.items[] (instantané)
  id            uuid primary key default gen_random_uuid(),
  order_id      uuid not null references public.orders(id) on delete cascade,
  product_id    uuid references public.products(id) on delete set null,
  product_name  text not null,                         -- nom au moment de l'achat
  product_image text,
  unit          text not null default '',
  quantity      integer not null check (quantity > 0),
  price         numeric(14,2) not null check (price >= 0),  -- prix verrouillé payé
  subtotal      numeric(14,2) generated always as (price * quantity) stored
);
create index order_items_order_idx on public.order_items (order_id);
create index order_items_product_idx on public.order_items (product_id);

create table public.order_tracking (
  id          uuid primary key default gen_random_uuid(),
  order_id    uuid not null references public.orders(id) on delete cascade,
  status      text not null,
  description text not null,
  location    text,
  actor_id    uuid references public.users(id),
  created_at  timestamptz not null default now()
);
create index order_tracking_order_idx on public.order_tracking (order_id, created_at);

-- =============================================================================
-- Trade Assurance (escrow) & litiges
-- =============================================================================
create table public.trade_assurance (
  id              uuid primary key default gen_random_uuid(),
  order_id        uuid not null unique references public.orders(id) on delete restrict,
  buyer_id        uuid not null references public.users(id),
  supplier_id     uuid not null references public.users(id),
  amount          numeric(14,2) not null check (amount >= 0),
  currency        text not null default 'XAF',
  status          text not null default 'held' check (status in ('held','released','disputed','refunded')),
  buyer_confirmed boolean not null default false,
  auto_released   boolean not null default false,
  hold_until      timestamptz not null,
  created_at      timestamptz not null default now(),
  released_at     timestamptz
);
-- job de libération automatique
create index trade_assurance_expiry_idx on public.trade_assurance (hold_until) where status = 'held';

create table public.disputes (
  id          uuid primary key default gen_random_uuid(),
  ta_id       uuid not null references public.trade_assurance(id) on delete restrict,
  order_id    uuid not null references public.orders(id) on delete restrict,
  buyer_id    uuid not null references public.users(id),
  supplier_id uuid not null references public.users(id),
  reason      text not null,
  description text not null,
  status      text not null default 'open' check (status in ('open','resolved','rejected')),
  resolution  text,
  resolved_by uuid references public.users(id),
  created_at  timestamptz not null default now(),
  resolved_at timestamptz
);
create index disputes_status_idx on public.disputes (status, created_at desc);
-- un seul litige ouvert par escrow
create unique index disputes_one_open on public.disputes (ta_id) where status = 'open';

-- =============================================================================
-- Avis
-- =============================================================================
create table public.reviews (
  id          uuid primary key default gen_random_uuid(),
  product_id  uuid not null references public.products(id) on delete cascade,
  order_id    uuid not null references public.orders(id) on delete cascade,
  supplier_id uuid not null references public.users(id),
  user_id     uuid not null references public.users(id) on delete cascade,
  rating      numeric(2,1) not null check (rating between 1 and 5),
  comment     text not null default '',
  created_at  timestamptz not null default now(),
  unique (product_id, order_id, user_id)               -- « Déjà évalué »
);
create index reviews_product_idx on public.reviews (product_id, created_at desc);
create index reviews_supplier_idx on public.reviews (supplier_id);

-- =============================================================================
-- RFQ & devis
-- =============================================================================
create table public.rfqs (
  id                    uuid primary key default gen_random_uuid(),
  rfq_number            text not null unique,
  rfq_type              text not null check (rfq_type in ('private','public')),
  buyer_id              uuid not null references public.users(id) on delete restrict,
  -- privé : produit + fournisseur ciblés ; public : besoin libre
  product_id            uuid references public.products(id) on delete set null,
  product_name          text,                          -- instantané
  supplier_id           uuid references public.users(id),
  title                 text,
  description           text,
  category_id           uuid references public.categories(id) on delete set null,
  quantity              integer not null check (quantity > 0),
  unit                  text not null default 'unité',
  target_price          numeric(14,2) check (target_price >= 0),
  delivery_location     text not null,
  delivery_deadline     date,
  specifications        text,
  notes                 text,
  attachments           text[] not null default '{}',
  status                text not null default 'open' check (status in
                          ('open','comparing','accepted','ordered','closed','cancelled')),
  quote_count           integer not null default 0,
  best_price            numeric(14,2),
  accepted_quotation_id uuid,                          -- FK ajoutée après quotations
  created_at            timestamptz not null default now(),
  updated_at            timestamptz not null default now(),
  constraint rfqs_private_chk check (rfq_type <> 'private' or (product_id is not null and supplier_id is not null)),
  constraint rfqs_public_chk  check (rfq_type <> 'public'  or title is not null)
);
create index rfqs_buyer_idx on public.rfqs (buyer_id, created_at desc);
create index rfqs_supplier_idx on public.rfqs (supplier_id, created_at desc) where supplier_id is not null;
create index rfqs_public_open_idx on public.rfqs (created_at desc) where rfq_type = 'public' and status in ('open','comparing');
create trigger rfqs_updated_at before update on public.rfqs
  for each row execute function public.set_updated_at();

create table public.quotations (
  id                 uuid primary key default gen_random_uuid(),
  rfq_id             uuid not null references public.rfqs(id) on delete cascade,
  supplier_id        uuid not null references public.users(id),
  unit_price         numeric(14,2) not null check (unit_price >= 0),
  quantity           integer not null check (quantity > 0),
  total_price        numeric(14,2) generated always as (round(unit_price * quantity, 2)) stored,
  currency           text not null default 'XAF',
  delivery_time_days integer not null check (delivery_time_days >= 0),
  validity_days      integer not null default 30 check (validity_days > 0),
  moq                integer check (moq > 0),
  conditions         text,
  notes              text,
  status             text not null default 'pending' check (status in ('pending','accepted','rejected','expired')),
  reject_reason      text,
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now()
);
-- un seul devis actif par fournisseur et par RFQ
create unique index quotations_one_active on public.quotations (rfq_id, supplier_id) where status <> 'rejected';
create index quotations_supplier_idx on public.quotations (supplier_id, created_at desc);
create trigger quotations_updated_at before update on public.quotations
  for each row execute function public.set_updated_at();

alter table public.rfqs add constraint rfqs_accepted_quotation_fk
  foreign key (accepted_quotation_id) references public.quotations(id) on delete set null;
alter table public.orders add constraint orders_rfq_fk
  foreign key (rfq_id) references public.rfqs(id) on delete set null;

-- =============================================================================
-- Messagerie & notifications
-- =============================================================================
create table public.messages (
  id           uuid primary key default gen_random_uuid(),
  sender_id    uuid references public.users(id) on delete set null,  -- null = message système
  receiver_id  uuid not null references public.users(id) on delete cascade,
  product_id   uuid references public.products(id) on delete set null,
  content      text not null check (char_length(content) <= 5000),
  is_read      boolean not null default false,
  is_system    boolean not null default false,          -- ex sender_id = "system" / is_system_warning
  created_at   timestamptz not null default now(),
  constraint messages_system_chk check (is_system or sender_id is not null)
);
create index messages_receiver_idx on public.messages (receiver_id, created_at desc);
create index messages_sender_idx on public.messages (sender_id, created_at desc);
create index messages_unread_idx on public.messages (receiver_id) where not is_read;

create table public.bypass_attempts (                  -- tentatives de contact hors plateforme
  id               uuid primary key default gen_random_uuid(),
  user_id          uuid not null references public.users(id) on delete cascade,
  target_id        uuid references public.users(id) on delete set null,
  original_content text not null,
  reason           text not null,
  created_at       timestamptz not null default now()
);
create index bypass_attempts_user_idx on public.bypass_attempts (user_id, created_at desc);

create table public.notifications (
  id         uuid primary key default gen_random_uuid(),
  user_id    uuid not null references public.users(id) on delete cascade,
  type       text not null,
  title      text not null,
  message    text not null,
  related_id uuid,
  is_read    boolean not null default false,
  created_at timestamptz not null default now()
);
create index notifications_user_idx on public.notifications (user_id, created_at desc);
create index notifications_unread_idx on public.notifications (user_id) where not is_read;

-- =============================================================================
-- Contenu éditorial
-- =============================================================================
create table public.actualites (
  id           uuid primary key default gen_random_uuid(),
  slug         text not null unique,
  title        text not null,
  content      text not null,
  excerpt      text,
  image_url    text,
  tags         text[] not null default '{}',
  category     text,
  media        jsonb not null default '[]',             -- [{url,type,filename,size}]
  author_id    uuid references public.users(id) on delete set null,
  is_published boolean not null default false,
  published_at timestamptz,
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now()
);
create index actualites_published_idx on public.actualites (published_at desc) where is_published;
create trigger actualites_updated_at before update on public.actualites
  for each row execute function public.set_updated_at();

create table public.blog_posts (
  id           uuid primary key default gen_random_uuid(),
  title        text not null,
  title_en     text,
  content      text not null,
  content_en   text,
  excerpt      text,
  cover_image  text,
  tags         text[] not null default '{}',
  author_id    uuid references public.users(id) on delete set null,
  is_published boolean not null default false,
  views        integer not null default 0,
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now()
);
create index blog_posts_published_idx on public.blog_posts (created_at desc) where is_published;
create trigger blog_posts_updated_at before update on public.blog_posts
  for each row execute function public.set_updated_at();

-- =============================================================================
-- Admin & OTP
-- =============================================================================
create table public.admin_logs (
  id          uuid primary key default gen_random_uuid(),
  admin_id    uuid references public.users(id) on delete set null,
  admin_name  text not null,                            -- conservé si l'admin disparaît
  action      text not null,
  target_type text,
  target_id   text,                                     -- pas toujours un uuid
  detail      text not null,
  created_at  timestamptz not null default now()
);
create index admin_logs_admin_idx on public.admin_logs (admin_id, created_at desc);
create index admin_logs_action_idx on public.admin_logs (action, created_at desc);
create index admin_logs_created_idx on public.admin_logs (created_at desc);
-- Mongo avait un TTL d'un an : à reproduire par une tâche planifiée (pg_cron) :
--   delete from public.admin_logs where created_at < now() - interval '1 year';

create table public.otp_codes (                       -- repli quand Redis est indisponible
  user_id    uuid not null references public.users(id) on delete cascade,
  purpose    text not null check (purpose in
               ('verify_email','verify_phone','change_email','reset_password','login_2fa','order_confirm')),
  code_hash  text not null,                            -- ne plus stocker le code en clair
  attempts   smallint not null default 0 check (attempts <= 10),
  expires_at timestamptz not null,
  primary key (user_id, purpose)
);
create index otp_codes_expiry_idx on public.otp_codes (expires_at);

-- =============================================================================
-- Row Level Security
-- =============================================================================
do $$
declare t text;
begin
  foreach t in array array[
    'users','categories','products','favorites','product_views','storefronts','cart_items',
    'payment_transactions','orders','order_items','order_tracking','trade_assurance','disputes',
    'reviews','rfqs','quotations','messages','bypass_attempts','notifications','actualites',
    'blog_posts','admin_logs','otp_codes']
  loop
    -- pas de FORCE : le propriétaire (rôle du backend) doit garder l'accès complet
    execute format('alter table public.%I enable row level security', t);
  end loop;
end $$;

-- Aucun accès client par défaut (Supabase accorde tout à anon/authenticated sur public).
revoke all on all tables    in schema public from anon, authenticated;
revoke all on all sequences in schema public from anon, authenticated;
revoke all on all functions in schema public from anon, authenticated;
alter default privileges in schema public revoke all on tables    from anon, authenticated;
alter default privileges in schema public revoke all on sequences from anon, authenticated;
alter default privileges in schema public revoke all on functions from anon, authenticated;

-- Lecture seule de « mes lignes », uniquement là où le navigateur s'abonne (Realtime).
-- Aucune politique INSERT/UPDATE/DELETE : toute écriture passe par l'API.
grant select on public.messages, public.notifications, public.orders, public.order_tracking
  to authenticated;

create policy messages_select_own on public.messages for select to authenticated
  using (sender_id = auth.uid() or receiver_id = auth.uid());

create policy notifications_select_own on public.notifications for select to authenticated
  using (user_id = auth.uid());

create policy orders_select_party on public.orders for select to authenticated
  using (buyer_id = auth.uid() or supplier_id = auth.uid());

create policy order_tracking_select_party on public.order_tracking for select to authenticated
  using (exists (select 1 from public.orders o
                 where o.id = order_tracking.order_id
                   and (o.buyer_id = auth.uid() or o.supplier_id = auth.uid())));
