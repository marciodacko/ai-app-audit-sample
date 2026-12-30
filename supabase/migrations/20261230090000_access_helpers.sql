-- Helpers used by the access rules in the migrations that follow.
--
-- They live in a schema the API does not expose, so nobody can call them from
-- a browser. They run with the owner's rights (SECURITY DEFINER) because they
-- must read rows the caller is not allowed to read, they pin search_path, and
-- each one answers a single yes/no (or a count) and returns no row data.

create schema if not exists private;
revoke all on schema private from public;
grant usage on schema private to anon, authenticated, service_role;

-- The admin check already existed, in the exposed schema and without a fixed
-- search_path. Policies keep pointing at it after the move.
alter function public.is_admin() set schema private;
alter function private.is_admin() set search_path = '';

-- True when the caller owns the salon or is linked to it as staff.
create function private.is_salon_member(p_salon_id uuid)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select exists (
      select 1 from public.salons s
      where s.id = p_salon_id and s.owner_id = (select auth.uid())
    )
    or exists (
      select 1 from public.salon_staff st
      where st.salon_id = p_salon_id and st.user_id = (select auth.uid())
    );
$$;

-- True when the profile belongs to someone who booked at a salon of the caller.
create function private.is_my_customer(p_profile_id uuid)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select exists (
    select 1 from public.bookings b
    where b.customer_id = p_profile_id
      and private.is_salon_member(b.salon_id)
  );
$$;

-- How many spots of a slot are taken. A number only: no booking data leaves.
create function private.bookings_in_slot(p_slot_id uuid)
returns integer
language sql
stable
security definer
set search_path = ''
as $$
  select count(*)::integer
  from public.bookings b
  where b.slot_id = p_slot_id
    and b.status in ('confirmed', 'completed');
$$;

revoke execute on all functions in schema private from public;
grant execute on all functions in schema private to anon, authenticated, service_role;

-- The rules filter on these columns for every row they check.
create index if not exists bookings_slot_id_idx on public.bookings (slot_id);
create index if not exists bookings_salon_id_idx on public.bookings (salon_id);
create index if not exists bookings_customer_id_idx on public.bookings (customer_id);
create index if not exists salon_staff_user_id_idx on public.salon_staff (user_id);
create index if not exists salons_owner_id_idx on public.salons (owner_id);
