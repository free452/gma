-- GMA Shield: security event log
-- Supabase Dashboard > SQL Editor で実行してください。

create table if not exists public.gma_security_events (
    id bigint generated always as identity primary key,
    user_id uuid not null references auth.users(id) on delete cascade,
    event_type text not null,
    severity text not null default 'info'
        check (severity in ('info', 'warning', 'critical')),
    description text not null,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

create index if not exists gma_security_events_created_at_idx
    on public.gma_security_events (created_at desc);

create index if not exists gma_security_events_user_id_idx
    on public.gma_security_events (user_id, created_at desc);

alter table public.gma_security_events enable row level security;

revoke all on public.gma_security_events from anon, authenticated;
grant select, insert on public.gma_security_events to authenticated;
grant usage, select on sequence public.gma_security_events_id_seq to authenticated;

drop policy if exists "Users can insert own security events"
    on public.gma_security_events;
create policy "Users can insert own security events"
    on public.gma_security_events
    for insert
    to authenticated
    with check (user_id = auth.uid());

drop policy if exists "Users and admins can read security events"
    on public.gma_security_events;
create policy "Users and admins can read security events"
    on public.gma_security_events
    for select
    to authenticated
    using (
        user_id = auth.uid()
        or exists (
            select 1
            from public.gma_admins a
            where a.user_id = auth.uid()
        )
    );
