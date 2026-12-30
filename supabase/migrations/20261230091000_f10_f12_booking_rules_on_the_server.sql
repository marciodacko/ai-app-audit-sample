-- F-10 and F-12: every booking rule lived in the browser.
--
-- The booking form decided the price, and only the form checked that the time
-- was free. A request sent straight to the API could set any price, mark the
-- booking as paid, book a time in the past or overfill a slot.
--
-- This trigger applies the rules in the database, where the browser cannot
-- skip them. Row-level security still decides WHO may write a booking; the
-- trigger decides WHAT a booking may contain.

create function private.enforce_booking_rules()
returns trigger
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_slot public.slots%rowtype;
  v_service public.services%rowtype;
  v_takes_a_spot boolean;
begin
  -- Server-side code (service role, SQL editor, migrations) is trusted.
  -- These rules are for requests that arrive through the public API.
  if current_user not in ('anon', 'authenticated') then
    return new;
  end if;

  select * into v_slot from public.slots where id = new.slot_id;

  if tg_op = 'INSERT' then
    select * into v_service from public.services where id = new.service_id;

    if v_slot.id is null or v_service.id is null
       or v_service.salon_id <> v_slot.salon_id
       or not v_service.active then
      raise exception 'This service is not offered at this time';
    end if;
    if v_slot.starts_at <= now() then
      raise exception 'This time has already passed';
    end if;

    -- F-10: the server sets everything that decides money.
    new.salon_id := v_slot.salon_id;
    new.price_cents := v_service.price_cents;
    new.status := 'confirmed';
    new.paid := false;
    new.paid_at := null;
    new.payment_ref := null;
  else
    if new.id is distinct from old.id
       or new.salon_id is distinct from old.salon_id
       or new.slot_id is distinct from old.slot_id
       or new.service_id is distinct from old.service_id
       or new.customer_id is distinct from old.customer_id
       or new.price_cents is distinct from old.price_cents
       or new.payment_ref is distinct from old.payment_ref
       or new.created_at is distinct from old.created_at then
      raise exception 'This part of a booking cannot be changed'
        using errcode = '42501';
    end if;

    -- F-10: the salon records payments and outcomes. A customer may edit the
    -- pet details and cancel a confirmed booking.
    if not (private.is_salon_member(old.salon_id) or private.is_admin()) then
      if new.paid is distinct from old.paid or new.paid_at is distinct from old.paid_at then
        raise exception 'Only the salon can record a payment'
          using errcode = '42501';
      end if;
      if new.status is distinct from old.status
         and not (old.status = 'confirmed' and new.status = 'cancelled') then
        raise exception 'A customer can only cancel a confirmed booking'
          using errcode = '42501';
      end if;
    end if;
  end if;

  -- F-12: capacity. Checked when a booking takes a spot it did not hold before.
  v_takes_a_spot := new.status in ('confirmed', 'completed')
    and (tg_op = 'INSERT' or old.status not in ('confirmed', 'completed'));

  if v_takes_a_spot then
    -- Requests for the same slot wait here, one at a time, until the request
    -- ahead of them has committed. Without the lock, two requests could both
    -- count "1 spot left" and both be accepted.
    perform pg_advisory_xact_lock(hashtextextended(new.slot_id::text, 0));

    if private.bookings_in_slot(new.slot_id) >= v_slot.capacity then
      raise sqlstate 'PT409' using message = 'This time is full';
    end if;
  end if;

  return new;
end;
$$;

create trigger enforce_booking_rules
  before insert or update on public.bookings
  for each row execute function private.enforce_booking_rules();
