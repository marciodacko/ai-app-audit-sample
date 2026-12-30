-- F-07: profiles and the staff list (with pending invitations) were public.
--
-- "viewable by everyone" exposed every name, e-mail, phone and role to anyone
-- with the public key, and the e-mail addresses of people who had been
-- invited but had not signed up yet.

drop policy "Profiles are viewable by everyone" on public.profiles;

create policy "Users can view their own profile"
  on public.profiles for select
  to authenticated
  using ((select auth.uid()) = id);

create policy "Salon team can view the profiles of their customers"
  on public.profiles for select
  to authenticated
  using (private.is_my_customer(id));

create policy "Admins can view all profiles"
  on public.profiles for select
  to authenticated
  using (private.is_admin());

revoke all on table public.profiles from anon;

drop policy "Staff are viewable by everyone" on public.salon_staff;

-- Owners and admins already see the team through their own policies.
create policy "Staff can view their own membership"
  on public.salon_staff for select
  to authenticated
  using (user_id = (select auth.uid()));

revoke all on table public.salon_staff from anon;
