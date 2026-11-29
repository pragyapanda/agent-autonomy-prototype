-- Lintel app database (Supabase / Postgres).
-- This is the system of record: real message text lives here, protected by row level security.
-- Langfuse only ever receives masked text (see agent/pii.py).

create extension if not exists pgcrypto;

-- People and homes ---------------------------------------------------------

create table landlords (
  id            uuid primary key default gen_random_uuid(),
  auth_user_id  uuid unique references auth.users (id) on delete cascade,
  name          text not null,
  email         text not null,
  created_at    timestamptz not null default now()
);

create table properties (
  id           uuid primary key default gen_random_uuid(),
  landlord_id  uuid not null references landlords (id) on delete cascade,
  address      text not null,
  created_at   timestamptz not null default now()
);

create table tenants (
  id           uuid primary key default gen_random_uuid(),
  landlord_id  uuid not null references landlords (id) on delete cascade,
  property_id  uuid not null references properties (id) on delete cascade,
  name         text not null,
  email        text,
  phone        text,
  created_at   timestamptz not null default now()
);

-- Conversations and what the agent did ------------------------------------

create table conversations (
  id           uuid primary key default gen_random_uuid(),
  landlord_id  uuid not null references landlords (id) on delete cascade,
  tenant_id    uuid not null references tenants (id) on delete cascade,
  channel      text not null default 'email',
  started_at   timestamptz not null default now()
);

create table messages (
  id               uuid primary key default gen_random_uuid(),
  conversation_id  uuid not null references conversations (id) on delete cascade,
  landlord_id      uuid not null references landlords (id) on delete cascade,
  sender           text not null check (sender in ('tenant', 'agent', 'landlord')),
  body             text not null,
  trace_id         text,              -- Langfuse trace for this message, if tracing was on
  created_at       timestamptz not null default now()
);

create table drafts (
  id                uuid primary key default gen_random_uuid(),
  message_id        uuid not null references messages (id) on delete cascade,
  landlord_id       uuid not null references landlords (id) on delete cascade,
  topic             text not null check (topic in ('late_rent', 'repair', 'deposit', 'rent_increase', 'general')),
  urgency           text not null check (urgency in ('low', 'normal', 'high')),
  body              text not null,
  citations         text[] not null default '{}',   -- lease clauses and ledger ids, e.g. {§3.4,C-2026-12}
  status            text not null check (status in ('suggested', 'held', 'sent', 'rejected')),
  validator_result  jsonb not null,                 -- {passed, code_issues, grounded, cites_source, tone_ok, model_issues}
  trace_id          text,
  cost_usd          numeric(10, 6),
  created_at        timestamptz not null default now()
);

create table landlord_decisions (
  id             uuid primary key default gen_random_uuid(),
  draft_id       uuid not null references drafts (id) on delete cascade,
  landlord_id    uuid not null references landlords (id) on delete cascade,
  decision       text not null check (decision in ('approve', 'edit', 'reject')),
  final_body     text,
  edit_distance  integer check (edit_distance >= 0),  -- characters changed; 0 for approve
  decided_at     timestamptz not null default now()
);

create table autonomy_state (
  landlord_id  uuid not null references landlords (id) on delete cascade,
  topic        text not null,
  level        smallint not null check (level between 0 and 2),  -- 0 suggest only, 1 act with approval, 2 act and report
  decisions    integer not null default 0,
  approved     integer not null default 0,   -- approved as drafted; decisions minus approved = overrides
  errors       integer not null default 0,
  updated_at   timestamptz not null default now(),
  primary key (landlord_id, topic),
  -- Money moving and contract changing topics never act on their own.
  constraint money_topics_capped check (topic not in ('deposit', 'rent_increase') or level <= 1)
);

create table audit_log (
  id           uuid primary key default gen_random_uuid(),
  landlord_id  uuid not null references landlords (id) on delete cascade,
  at           timestamptz not null default now(),
  actor        text not null check (actor in ('agent', 'landlord', 'system')),
  topic        text,
  event        text not null,
  detail       jsonb not null default '{}'
);

create index on messages (conversation_id, created_at);
create index on drafts (landlord_id, topic, created_at);
create index on landlord_decisions (landlord_id, decided_at);
create index on audit_log (landlord_id, at desc);

-- Row level security: a signed in landlord sees only their own rows -----------
-- The agent writes with the service role key, which bypasses RLS on purpose.

create or replace function current_landlord_id() returns uuid
language sql stable security definer set search_path = public as $$
  select id from landlords where auth_user_id = auth.uid()
$$;

alter table landlords enable row level security;
create policy "own profile" on landlords
  for all using (auth_user_id = auth.uid()) with check (auth_user_id = auth.uid());

do $$
declare t text;
begin
  foreach t in array array['properties', 'tenants', 'conversations', 'messages', 'drafts',
                           'landlord_decisions', 'autonomy_state', 'audit_log'] loop
    execute format('alter table %I enable row level security', t);
    execute format(
      'create policy "own rows" on %I for all using (landlord_id = current_landlord_id()) with check (landlord_id = current_landlord_id())',
      t);
  end loop;
end $$;

-- The audit log is append only for landlords: no edits, no deletes.
drop policy "own rows" on audit_log;
create policy "read own" on audit_log for select using (landlord_id = current_landlord_id());
create policy "append own" on audit_log for insert with check (landlord_id = current_landlord_id());
