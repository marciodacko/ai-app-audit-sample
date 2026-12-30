-- Waitlist: when a slot is full, customers can leave their contact details.

create table public.waitlist (
  id uuid primary key default gen_random_uuid(),
  slot_id uuid not null references public.slots (id) on delete cascade,
  salon_id uuid not null references public.salons (id) on delete cascade,
  customer_id uuid references auth.users (id) on delete cascade,
  contact_name text not null,
  contact_phone text not null,
  pet_name text not null,
  created_at timestamptz not null default now()
);

create index waitlist_slot_id_idx on public.waitlist (slot_id);
