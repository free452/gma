-- GMA chat daily quota
-- Run in Supabase SQL Editor. Uses gma_user_plans created by GMA_IMAGE_STUDIO_LIMITS.sql.

create table if not exists public.gma_chat_usage (
    user_id uuid not null references auth.users(id) on delete cascade,
    usage_date date not null,
    used integer not null default 0 check (used >= 0),
    updated_at timestamptz not null default now(),
    primary key (user_id, usage_date)
);

alter table public.gma_chat_usage enable row level security;
revoke all on public.gma_chat_usage from anon, authenticated;

create or replace function public.gma_get_chat_usage()
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
    v_uid uuid := auth.uid();
    v_plan text := 'free';
    v_used integer := 0;
    v_today date := (now() at time zone 'Asia/Tokyo')::date;
begin
    if v_uid is null then raise exception 'Authentication required'; end if;

    select p.plan into v_plan
    from public.gma_user_plans p where p.user_id = v_uid;

    if v_plan = 'pro' then
        return jsonb_build_object('plan','pro','used',0,'limit',null,'remaining',null,'unlimited',true,'usage_date',v_today);
    end if;

    select coalesce(u.used,0) into v_used
    from public.gma_chat_usage u
    where u.user_id = v_uid and u.usage_date = v_today;

    return jsonb_build_object(
        'plan','free','used',v_used,'limit',1000,
        'remaining',greatest(1000-v_used,0),'unlimited',false,'usage_date',v_today
    );
end;
$$;

create or replace function public.gma_reserve_chat_message()
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
    v_uid uuid := auth.uid();
    v_plan text := 'free';
    v_used integer := 0;
    v_today date := (now() at time zone 'Asia/Tokyo')::date;
begin
    if v_uid is null then raise exception 'Authentication required'; end if;

    select p.plan into v_plan
    from public.gma_user_plans p where p.user_id = v_uid;

    if v_plan = 'pro' then
        return jsonb_build_object('allowed',true,'plan','pro','unlimited',true);
    end if;

    insert into public.gma_chat_usage(user_id,usage_date,used)
    values(v_uid,v_today,0)
    on conflict(user_id,usage_date) do nothing;

    update public.gma_chat_usage
       set used = used + 1, updated_at = now()
     where user_id = v_uid and usage_date = v_today and used < 1000
    returning used into v_used;

    if not found then
        select used into v_used from public.gma_chat_usage
        where user_id = v_uid and usage_date = v_today;
        return jsonb_build_object('allowed',false,'plan','free','used',v_used,'limit',1000,'remaining',0);
    end if;

    return jsonb_build_object('allowed',true,'plan','free','used',v_used,'limit',1000,'remaining',1000-v_used);
end;
$$;

create or replace function public.gma_refund_chat_message()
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
    if v_uid is null then raise exception 'Authentication required'; end if;

    update public.gma_chat_usage
       set used = greatest(used-1,0), updated_at = now()
     where user_id = v_uid and usage_date = v_today
    returning used into v_used;

    return jsonb_build_object('refunded',found,'used',coalesce(v_used,0));
end;
$$;

revoke all on function public.gma_get_chat_usage() from public;
revoke all on function public.gma_reserve_chat_message() from public;
revoke all on function public.gma_refund_chat_message() from public;
grant execute on function public.gma_get_chat_usage() to authenticated;
grant execute on function public.gma_reserve_chat_message() to authenticated;
grant execute on function public.gma_refund_chat_message() to authenticated;

-- Grant PRO only after verifying payment/entitlement server-side:
-- insert into public.gma_user_plans(user_id,plan)
-- values ('AUTH-USER-UUID','pro')
-- on conflict(user_id) do update set plan='pro',updated_at=now();
