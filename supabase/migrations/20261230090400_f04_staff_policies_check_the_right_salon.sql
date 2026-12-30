-- F-04: staff of one salon could read and change the bookings of every salon.
--
-- The old policies compared a column with itself:
--
--   exists (select 1 from public.salon_staff
--           where user_id = auth.uid() and salon_id = salon_id)
--
-- Inside the subquery both "salon_id" are salon_staff.salon_id, so the test is
-- always true for anyone who is staff anywhere. The new policies pass the
-- booking's salon to a helper, which leaves no room for that mistake.

drop policy "Staff can view salon bookings" on public.bookings;
drop policy "Staff can update salon bookings" on public.bookings;

create policy "Staff can view salon bookings"
  on public.bookings for select
  to authenticated
  using (private.is_salon_member(bookings.salon_id));

create policy "Staff can update salon bookings"
  on public.bookings for update
  to authenticated
  using (private.is_salon_member(bookings.salon_id))
  with check (private.is_salon_member(bookings.salon_id));
