-- F-05: the booking_details view returned every booking to anyone.
--
-- A view runs with the rights of its owner unless told otherwise, so the
-- row-level security on bookings and profiles did not apply to it.
-- security_invoker makes the view obey the policies of whoever queries it.

alter view public.booking_details set (security_invoker = on);

revoke all on table public.booking_details from anon, authenticated;
grant select on table public.booking_details to authenticated;

-- slot_availability has to stay public: the booking page shows free spots to
-- visitors. It gets the same treatment anyway, and takes the one thing a
-- visitor may not read (how many bookings a slot has) from a function that
-- returns a number and nothing else.
drop view public.slot_availability;

create view public.slot_availability
with (security_invoker = on) as
select
  s.id as slot_id,
  s.salon_id,
  s.starts_at,
  s.capacity,
  greatest(s.capacity - private.bookings_in_slot(s.id), 0) as spots_left
from public.slots s;

revoke all on table public.slot_availability from anon, authenticated;
grant select on table public.slot_availability to anon, authenticated;
