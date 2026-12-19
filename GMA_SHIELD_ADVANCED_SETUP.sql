-- GMA Shield advanced account restrictions
-- Run in Supabase SQL Editor after the original GMA_SHIELD_SETUP.sql.

create table if not exists public.gma_account_restrictions (
    user_id uuid primary key references auth.users(id) on delete cascade,
    reason text not null,
    expires_at timestamptz not null,
    created_by uuid not null references auth.users(id),
    created_at timestamptz not null default now()
);

alter table public.gma_account_restrictions enable row level security;
revoke all on public.gma_account_restrictions from anon, authenticated;
grant select on public.gma_account_restrictions to authenticated;

drop policy if exists "Users and admins can read restrictions"
    on public.gma_account_restrictions;
create policy "Users and admins can read restrictions"
    on public.gma_account_restrictions
    for select to authenticated
    using (
        user_id = (select auth.uid())
        or exists (
            select 1 from public.gma_admins a
            where a.user_id = (select auth.uid())
        )
    );

create or replace function public.gma_is_account_restricted()
returns boolean
language sql
security definer
set search_path = ''
as $$
    select exists (
        select 1
        from public.gma_account_restrictions r
        where r.user_id = auth.uid()
          and r.expires_at > now()
    );
$$;

create or replace function public.gma_admin_set_restriction(
    p_user_id uuid,
    p_minutes integer,
    p_reason text
)
returns void
language plpgsql
security definer
set search_path = ''
as $$
begin
    if not exists (
        select 1 from public.gma_admins a
        where a.user_id = auth.uid()
    ) then
        raise exception 'admin_required';
    end if;

    if p_user_id is null or p_user_id = auth.uid() then
        raise exception 'invalid_target_user';
    end if;

    if p_minutes is null or p_minutes < 1 or p_minutes > 1440 then
        raise exception 'minutes_out_of_range';
    end if;

    if p_reason is null or length(trim(p_reason)) < 3 then
        raise exception 'reason_required';
    end if;

    insert into public.gma_account_restrictions
        (user_id, reason, expires_at, created_by, created_at)
    values
        (p_user_id, trim(p_reason), now() + make_interval(mins => p_minutes),
         auth.uid(), now())
    on conflict (user_id) do update
    set reason = excluded.reason,
        expires_at = excluded.expires_at,
        created_by = excluded.created_by,
        created_at = now();

    insert into public.gma_security_events
        (user_id, event_type, severity, description, metadata)
    values
        (p_user_id, 'account_restriction_set', 'warning',
         '管理者がアカウントに一時制限を設定しました。',
         jsonb_build_object('minutes', p_minutes, 'reason', trim(p_reason)));
end;
$$;

create or replace function public.gma_admin_clear_restriction(
    p_user_id uuid
)
returns void
language plpgsql
security definer
set search_path = ''
as $$
begin
    if not exists (
        select 1 from public.gma_admins a
        where a.user_id = auth.uid()
    ) then
        raise exception 'admin_required';
    end if;

    delete from public.gma_account_restrictions
    where user_id = p_user_id;

    insert into public.gma_security_events
        (user_id, event_type, severity, description, metadata)
    values
        (p_user_id, 'account_restriction_cleared', 'info',
         '管理者がアカウントの一時制限を解除しました。',
         '{}'::jsonb);
end;
$$;

revoke all on function public.gma_is_account_restricted() from public, anon;
revoke all on function public.gma_admin_set_restriction(uuid, integer, text) from public, anon;
revoke all on function public.gma_admin_clear_restriction(uuid) from public, anon;
grant execute on function public.gma_is_account_restricted() to authenticated;
grant execute on function public.gma_admin_set_restriction(uuid, integer, text) to authenticated;
grant execute on function public.gma_admin_clear_restriction(uuid) to authenticated;
