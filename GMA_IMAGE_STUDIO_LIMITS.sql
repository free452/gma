-- GMA Image Studio daily quota
-- Run this entire file in Supabase SQL Editor.

create table if not exists public.gma_user_plans (
    user_id uuid primary key references auth.users(id) on delete cascade,
    plan text not null default 'free' check (plan in ('free', 'pro')),
    updated_at timestamptz not null default now()
);

create table if not exists public.gma_image_usage (
    user_id uuid not null references auth.users(id) on delete cascade,
    usage_date date not null,
    used integer not null default 0 check (used >= 0),
    updated_at timestamptz not null default now(),
    primary key (user_id, usage_date)
);

alter table public.gma_user_plans enable row level security;
alter table public.gma_image_usage enable row level security;

revoke all on public.gma_user_plans from anon, authenticated;
revoke all on public.gma_image_usage from anon, authenticated;

create or replace function public.gma_get_image_usage()
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
    v_uid uuid := auth.uid();
    v_plan text := 'free';
    v_limit integer := 5;
    v_used integer := 0;
    v_today date := (now() at time zone 'Asia/Tokyo')::date;
begin
    if v_uid is null then
        raise exception 'Authentication required';
    end if;

    select p.plan into v_plan
    from public.gma_user_plans p
    where p.user_id = v_uid;

    if v_plan = 'pro' then
        v_limit := 20;
    else
        v_plan := 'free';
        v_limit := 5;
    end if;

    select coalesce(u.used, 0) into v_used
    from public.gma_image_usage u
    where u.user_id = v_uid and u.usage_date = v_today;

    return jsonb_build_object(
        'plan', v_plan,
        'used', v_used,
        'limit', v_limit,
        'remaining', greatest(v_limit - v_used, 0),
        'usage_date', v_today
    );
end;
$$;

create or replace function public.gma_reserve_image_generation()
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
    v_uid uuid := auth.uid();
    v_plan text := 'free';
    v_limit integer := 5;
    v_used integer := 0;
    v_today date := (now() at time zone 'Asia/Tokyo')::date;
begin
    if v_uid is null then
        raise exception 'Authentication required';
    end if;

    select p.plan into v_plan
    from public.gma_user_plans p
    where p.user_id = v_uid;

    if v_plan = 'pro' then
        v_limit := 20;
    else
        v_plan := 'free';
        v_limit := 5;
    end if;

    insert into public.gma_image_usage (user_id, usage_date, used)
    values (v_uid, v_today, 0)
    on conflict (user_id, usage_date) do nothing;

    update public.gma_image_usage
       set used = used + 1, updated_at = now()
     where user_id = v_uid
       and usage_date = v_today
       and used < v_limit
    returning used into v_used;

    if not found then
        select used into v_used
        from public.gma_image_usage
        where user_id = v_uid and usage_date = v_today;

        return jsonb_build_object(
            'allowed', false,
            'plan', v_plan,
            'used', v_used,
            'limit', v_limit,
            'remaining', 0,
            'usage_date', v_today
        );
    end if;

    return jsonb_build_object(
        'allowed', true,
        'plan', v_plan,
        'used', v_used,
        'limit', v_limit,
        'remaining', greatest(v_limit - v_used, 0),
        'usage_date', v_today
    );
end;
$$;

create or replace function public.gma_refund_image_generation()
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
    v_uid uuid := auth.uid();
    v_today date := (now() at time zone 'Asia/Tokyo')::date;
    v_used integer := 0;
begin
    if v_uid is null then
        raise exception 'Authentication required';
    end if;

    update public.gma_image_usage
       set used = greatest(used - 1, 0), updated_at = now()
     where user_id = v_uid and usage_date = v_today
    returning used into v_used;

    return jsonb_build_object('refunded', found, 'used', coalesce(v_used, 0));
end;
$$;

revoke all on function public.gma_get_image_usage() from public;
revoke all on function public.gma_reserve_image_generation() from public;
revoke all on function public.gma_refund_image_generation() from public;
grant execute on function public.gma_get_image_usage() to authenticated;
grant execute on function public.gma_reserve_image_generation() to authenticated;
grant execute on function public.gma_refund_image_generation() to authenticated;

-- Pro entitlement is intentionally managed by the project owner/admin.
-- Example (replace the UUID with the user's Supabase Auth UID):
-- insert into public.gma_user_plans (user_id, plan)
-- values ('00000000-0000-0000-0000-000000000000', 'pro')
-- on conflict (user_id) do update set plan = 'pro', updated_at = now();
