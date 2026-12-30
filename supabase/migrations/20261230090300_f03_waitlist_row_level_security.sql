-- F-03: the waitlist table had no row-level security at all.
--
-- Anyone holding the public key could read, insert and delete every entry.
-- Now: a customer manages their own entries, the team of a salon sees and
-- clears the entries of that salon, and visitors have no access.

alter table public.waitlist enable row level security;

revoke all on table public.waitlist from anon, authenticated;
grant select, insert, delete on table public.waitlist to authenticated;

create policy "Customers can join a waitlist as themselves"
  on public.waitlist for insert
  to authenticated
  with check (
    customer_id = (select auth.uid())
    -- the browser sends both ids: the slot must belong to that salon
    and exists (
      select 1 from public.slots s
      where s.id = waitlist.slot_id and s.salon_id = waitlist.salon_id
    )
  );

create policy "Customers can view their own waitlist entries"
  on public.waitlist for select
  to authenticated
  using (customer_id = (select auth.uid()));

create policy "Customers can leave a waitlist"
  on public.waitlist for delete
  to authenticated
  using (customer_id = (select auth.uid()));

create policy "Salon team can view their waitlist"
  on public.waitlist for select
  to authenticated
  using (private.is_salon_member(salon_id));

create policy "Salon team can clear their waitlist"
  on public.waitlist for delete
  to authenticated
  using (private.is_salon_member(salon_id));

create policy "Admins can manage the waitlist"
  on public.waitlist for all
  to authenticated
  using (private.is_admin());

create index if not exists waitlist_salon_id_idx on public.waitlist (salon_id);
