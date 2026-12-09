-- Optional persistence for the server-side VeriClaim application.
-- Run as a Supabase migration. Do not expose the service-role key in the browser.
create table if not exists public.claims (
    claim_id text primary key,
    policy_id text not null,
    incident_date date not null,
    incident_type text not null,
    input_json jsonb not null,
    created_at timestamptz not null default now()
);

create table if not exists public.evidence_stores (
    claim_id text primary key references public.claims(claim_id) on delete cascade,
    evidence_json jsonb not null,
    created_at timestamptz not null default now()
);

create table if not exists public.decisions (
    claim_id text primary key references public.claims(claim_id) on delete cascade,
    decision text not null check (decision in ('covered','not_covered','undetermined')),
    route text not null check (route in ('automatic','human_review','fraud_review')),
    fraud_score numeric(4,3) not null check (fraud_score between 0 and 1),
    result_json jsonb not null,
    created_at timestamptz not null default now()
);

create index if not exists decisions_route_idx on public.decisions(route, created_at desc);

alter table public.claims enable row level security;
alter table public.evidence_stores enable row level security;
alter table public.decisions enable row level security;

-- No public anon/authenticated policies: backend service role only in this prototype.
comment on table public.claims is 'Synthetic or authorized claim input; no real customer data in the hackathon demo.';
comment on table public.evidence_stores is 'Validated evidence snapshots keyed by claim.';
comment on table public.decisions is 'Traceable claim decisions and routing outcomes.';
