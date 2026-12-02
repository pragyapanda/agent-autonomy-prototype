-- One row per agent run, with its cost. The monthly budget and the metrics report read from here.
-- Run after 001_init.sql.

create table run_costs (
  id            uuid primary key default gen_random_uuid(),
  landlord_id   uuid not null references landlords (id) on delete cascade,
  created_at    timestamptz not null default now(),
  topic         text,                                   -- null for safety alerts (no AI ran)
  outcome       text not null check (outcome in ('alert', 'suggest', 'held', 'sent')),
  cost_usd      numeric(12, 6) not null default 0,
  budget_level  text not null default 'normal' check (budget_level in ('normal', 'degrade', 'exhausted')),
  draft_model   text,                                   -- null when no draft was written
  trace_id      text
);

create index on run_costs (landlord_id, created_at);

alter table run_costs enable row level security;

create policy "landlord reads own runs" on run_costs
  for select using (landlord_id = current_landlord_id());
