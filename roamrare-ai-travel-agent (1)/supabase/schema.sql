-- RoamRare Supabase schema
-- Run this in the Supabase SQL Editor (Project -> SQL Editor -> New query).
-- Existing PostgreSQL tables with the same names and columns are already compatible.

create table if not exists public.roam_saved_destinations (
  session_id text not null,
  destination_id text not null,
  created_at timestamptz not null default now(),
  primary key (session_id, destination_id)
);

create table if not exists public.roam_trips (
  id text primary key,
  session_id text not null,
  destination_id text not null,
  title text not null,
  preferences jsonb not null,
  itinerary jsonb not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists roam_trips_session_idx
  on public.roam_trips (session_id);

-- Lock down direct browser access. FastAPI accesses Supabase strictly on the server
-- using SUPABASE_SERVICE_ROLE_KEY via the private storage worker.
alter table public.roam_saved_destinations enable row level security;
alter table public.roam_trips enable row level security;

-- Ensure the server-side service_role has table access (some Supabase projects
-- do not grant default privileges on tables created in the SQL Editor).
grant usage on schema public to service_role;
grant select, insert, update, delete on table public.roam_saved_destinations to service_role;
grant select, insert, update, delete on table public.roam_trips to service_role;
