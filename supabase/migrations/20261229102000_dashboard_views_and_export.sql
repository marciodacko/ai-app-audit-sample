-- Views for the booking page and the salon dashboard, plus the customer export.

-- Spots left per slot (used by the public booking page)
create view public.slot_availability as
select
  s.id as slot_id,
  s.salon_id,
  s.starts_at,
  s.capacity,
  s.capacity - count(b.id) filter (where b.status in ('confirmed', 'completed')) as spots_left
from public.slots s
left join public.bookings b on b.slot_id = s.id
group by s.id;

-- Bookings with customer contact details (used by the salon dashboard)
create view public.booking_details as
select
  b.id,
  b.salon_id,
  b.slot_id,
  sl.starts_at,
  sv.name as service_name,
  b.pet_name,
  b.pet_notes,
  b.photo_path,
  b.price_cents,
  b.status,
  b.paid,
  b.created_at,
  p.full_name as customer_name,
  p.email as customer_email,
  p.phone as customer_phone
from public.bookings b
join public.slots sl on sl.id = b.slot_id
join public.services sv on sv.id = b.service_id
join public.profiles p on p.id = b.customer_id;

-- Customer export for the "Download CSV" button
create or replace function public.export_salon_customers(p_salon_id uuid)
returns table (
  full_name text,
  email text,
  phone text,
  bookings bigint,
  total_spent_cents bigint
)
language sql
security definer
as $$
  select
    p.full_name,
    p.email,
    p.phone,
    count(b.id) as bookings,
    coalesce(sum(b.price_cents) filter (where b.paid), 0) as total_spent_cents
  from public.bookings b
  join public.profiles p on p.id = b.customer_id
  where b.salon_id = p_salon_id
  group by p.id, p.full_name, p.email, p.phone
  order by count(b.id) desc, p.full_name;
$$;
