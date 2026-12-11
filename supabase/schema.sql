-- Anime Gacha initial schema for Supabase PostgreSQL.
-- Apply only after reviewing policies and moving all draw logic server-side.
create extension if not exists pgcrypto;

create table public.anime (
  id bigint generated always as identity primary key,
  title text not null,
  title_jp text,
  title_en text,
  synopsis text,
  created_at timestamptz not null default now()
);

create table public.characters (
  id bigint generated always as identity primary key,
  slug text unique,
  name text not null,
  name_jp text,
  name_en text,
  description text,
  status text not null default 'pending' check (status in ('pending','approved','disabled')),
  created_at timestamptz not null default now()
);

create table public.character_aliases (
  id bigint generated always as identity primary key,
  character_id bigint not null references public.characters(id) on delete cascade,
  alias text not null,
  language text,
  unique(character_id, alias, language)
);

create table public.character_appearances (
  character_id bigint not null references public.characters(id) on delete cascade,
  anime_id bigint not null references public.anime(id) on delete cascade,
  role_name text,
  primary key(character_id, anime_id)
);

create table public.data_sources (
  id bigint generated always as identity primary key,
  name text not null unique,
  policy_url text,
  enabled boolean not null default true,
  checked_at timestamptz
);

create table public.character_sources (
  id bigint generated always as identity primary key,
  character_id bigint not null references public.characters(id) on delete cascade,
  source_id bigint not null references public.data_sources(id),
  external_id text not null,
  source_url text,
  fetched_at timestamptz not null default now(),
  storage_allowed boolean not null default false,
  unique(source_id, external_id)
);

create table public.media_assets (
  id bigint generated always as identity primary key,
  character_id bigint not null references public.characters(id) on delete cascade,
  asset_url text,
  storage_path text,
  license_name text,
  attribution text,
  source_url text,
  permission_status text not null default 'pending'
    check(permission_status in ('pending','approved','rejected')),
  checked_at timestamptz
);

create table public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  display_name text,
  created_at timestamptz not null default now()
);

create table public.wallets (
  user_id uuid primary key references auth.users(id) on delete cascade,
  stardust integer not null default 3000 check(stardust >= 0),
  shards integer not null default 0 check(shards >= 0),
  updated_at timestamptz not null default now()
);

create table public.player_characters (
  user_id uuid not null references auth.users(id) on delete cascade,
  character_id bigint not null references public.characters(id),
  quantity integer not null default 1 check(quantity > 0),
  first_obtained_at timestamptz not null default now(),
  last_obtained_at timestamptz not null default now(),
  primary key(user_id, character_id)
);

create table public.gacha_banners (
  id bigint generated always as identity primary key,
  name text not null,
  active boolean not null default false,
  draw_cost integer not null default 100 check(draw_cost > 0),
  ten_draw_cost integer not null default 1000 check(ten_draw_cost > 0),
  pity_limit integer not null default 100 check(pity_limit > 0),
  starts_at timestamptz,
  ends_at timestamptz
);

create table public.gacha_pool (
  banner_id bigint not null references public.gacha_banners(id) on delete cascade,
  character_id bigint not null references public.characters(id),
  rarity text not null check(rarity in ('N','R','SR','SSR','UR')),
  weight integer not null check(weight > 0),
  primary key(banner_id, character_id)
);

create table public.player_gacha_state (
  user_id uuid not null references auth.users(id) on delete cascade,
  banner_id bigint not null references public.gacha_banners(id),
  pity_count integer not null default 0 check(pity_count >= 0),
  total_draws bigint not null default 0,
  updated_at timestamptz not null default now(),
  primary key(user_id, banner_id)
);

create table public.gacha_history (
  id bigint generated always as identity primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  banner_id bigint references public.gacha_banners(id),
  character_id bigint not null references public.characters(id),
  rarity text not null,
  is_duplicate boolean not null default false,
  request_id uuid not null,
  created_at timestamptz not null default now(),
  unique(user_id, request_id, character_id)
);

create index characters_name_idx on public.characters using gin (to_tsvector('simple', name));
create index character_sources_external_idx on public.character_sources(source_id, external_id);
create index gacha_history_user_time_idx on public.gacha_history(user_id, created_at desc);

alter table public.profiles enable row level security;
alter table public.wallets enable row level security;
alter table public.player_characters enable row level security;
alter table public.player_gacha_state enable row level security;
alter table public.gacha_history enable row level security;
alter table public.characters enable row level security;
alter table public.anime enable row level security;
alter table public.media_assets enable row level security;

create policy "profiles read own" on public.profiles for select using (auth.uid() = id);
create policy "wallet read own" on public.wallets for select using (auth.uid() = user_id);
create policy "collection read own" on public.player_characters for select using (auth.uid() = user_id);
create policy "gacha state read own" on public.player_gacha_state for select using (auth.uid() = user_id);
create policy "history read own" on public.gacha_history for select using (auth.uid() = user_id);
create policy "approved characters readable" on public.characters for select using (status = 'approved');
create policy "anime readable" on public.anime for select using (true);
create policy "approved assets readable" on public.media_assets for select using (permission_status = 'approved');

-- IMPORTANT:
-- Do not grant clients direct UPDATE access to wallets, pity, collections or history.
-- Implement draw/claim operations as authenticated server-side RPC/Edge Functions.
-- Use row locks, idempotency keys, server-side secure randomness and one DB transaction.
