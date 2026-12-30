-- F-06: export_salon_customers returned the customer list of any salon to anyone.
--
-- The function ran with the owner's rights and never asked who was calling.
-- Now it runs with the caller's rights (row-level security applies inside it),
-- refuses callers who do not own the salon, and visitors cannot execute it.
-- The dashboard only offers the export to owners; the server now agrees.

create or replace function public.export_salon_customers(p_salon_id uuid)
returns table (
  full_name text,
  email text,
  phone text,
  bookings bigint,
  total_spent_cents bigint
)
language plpgsql
stable
security invoker
set search_path = ''
as $$
begin
  if not (
    exists (
      select 1 from public.salons s
      where s.id = p_salon_id and s.owner_id = (select auth.uid())
    )
    or private.is_admin()
  ) then
    raise exception 'Only the owner of this salon can export its customers'
      using errcode = '42501';
  end if;

  return query
  select
    p.full_name,
    p.email,
    p.phone,
    count(b.id) as bookings,
    coalesce(sum(b.price_cents) filter (where b.paid), 0)::bigint as total_spent_cents
  from public.bookings b
  join public.profiles p on p.id = b.customer_id
  where b.salon_id = p_salon_id
  group by p.id, p.full_name, p.email, p.phone
  order by count(b.id) desc, p.full_name;
end;
$$;

revoke execute on function public.export_salon_customers(uuid) from public, anon;
grant execute on function public.export_salon_customers(uuid) to authenticated, service_role;
