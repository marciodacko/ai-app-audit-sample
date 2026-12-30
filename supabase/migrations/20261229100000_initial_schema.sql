-- Grooming Bookings: initial schema
-- Profiles, salons, services, time slots and bookings.

-- ---------------------------------------------------------------------------
-- Profiles (one row per auth user)
-- ---------------------------------------------------------------------------
create table public.profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  email text,
  full_name text,
  phone text,
  role text not null default 'customer',
  created_at timestamptz not null default now()
);

alter table public.profiles enable row level security;

create policy "Profiles are viewable by everyone"
  on public.profiles for select
  using (true);

create policy "Users can insert their own profile"
  on public.profiles for insert
  with check (auth.uid() = id);

create policy "Users can update their own profile"
  on public.profiles for update
  using (auth.uid() = id);

-- Create a profile automatically when a user signs up
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
as $$
begin
  insert into public.profiles (id, email, full_name, phone)
  values (
    new.id,
    new.email,
    new.raw_user_meta_data ->> 'full_name',
    new.raw_user_meta_data ->> 'phone'
  );
  return new;
end;
$$;

create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- Helper used by the admin policies
create or replace function public.is_admin()
returns boolean
language sql
security definer
stable
as $$
  select exists (
    select 1 from public.profiles
    where id = auth.uid() and role = 'admin'
  );
$$;

create policy "Admins can update any profile"
  on public.profiles for update
  using (public.is_admin());

-- ---------------------------------------------------------------------------
-- Salons
-- ---------------------------------------------------------------------------
create table public.salons (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users (id),
  name text not null,
  slug text not null unique,
  city text,
  phone text,
  created_at timestamptz not null default now()
);

alter table public.salons enable row level security;

create policy "Salons are viewable by everyone"
  on public.salons for select
  using (true);

create policy "Users can create their own salon"
  on public.salons for insert
  with check (auth.uid() = owner_id);

create policy "Owners can update their salon"
  on public.salons for update
  using (auth.uid() = owner_id);

create policy "Admins can manage salons"
  on public.salons for all
  using (public.is_admin());

-- ---------------------------------------------------------------------------
-- Services
-- ---------------------------------------------------------------------------
create table public.services (
  id uuid primary key default gen_random_uuid(),
  salon_id uuid not null references public.salons (id) on delete cascade,
  name text not null,
  duration_min integer not null default 60,
  price_cents integer not null,
  active boolean not null default true
);

alter table public.services enable row level security;

create policy "Services are viewable by everyone"
  on public.services for select
  using (true);

create policy "Owners can manage their services"
  on public.services for all
  using (
    exists (
      select 1 from public.salons s
      where s.id = services.salon_id and s.owner_id = auth.uid()
    )
  );

create policy "Admins can manage services"
  on public.services for all
  using (public.is_admin());

-- ---------------------------------------------------------------------------
-- Time slots
-- ---------------------------------------------------------------------------
create table public.slots (
  id uuid primary key default gen_random_uuid(),
  salon_id uuid not null references public.salons (id) on delete cascade,
  starts_at timestamptz not null,
  capacity integer not null default 2
);

alter table public.slots enable row level security;

create policy "Slots are viewable by everyone"
  on public.slots for select
  using (true);

create policy "Owners can manage their slots"
  on public.slots for all
  using (
    exists (
      select 1 from public.salons s
      where s.id = slots.salon_id and s.owner_id = auth.uid()
    )
  );

create policy "Admins can manage slots"
  on public.slots for all
  using (public.is_admin());

-- ---------------------------------------------------------------------------
-- Bookings
-- ---------------------------------------------------------------------------
create table public.bookings (
  id uuid primary key default gen_random_uuid(),
  salon_id uuid not null references public.salons (id),
  slot_id uuid not null references public.slots (id),
  service_id uuid not null references public.services (id),
  customer_id uuid not null references auth.users (id),
  pet_name text not null,
  pet_notes text,
  photo_path text,
  price_cents integer not null,
  status text not null default 'confirmed'
    check (status in ('confirmed', 'cancelled', 'completed', 'no_show')),
  paid boolean not null default false,
  paid_at timestamptz,
  created_at timestamptz not null default now()
);

alter table public.bookings enable row level security;

create policy "Customers can view their own bookings"
  on public.bookings for select
  using (auth.uid() = customer_id);

create policy "Customers can create bookings"
  on public.bookings for insert
  with check (auth.uid() = customer_id);

create policy "Customers can update their own bookings"
  on public.bookings for update
  using (auth.uid() = customer_id);

create policy "Owners can manage salon bookings"
  on public.bookings for all
  using (
    exists (
      select 1 from public.salons s
      where s.id = bookings.salon_id and s.owner_id = auth.uid()
    )
  );

create policy "Admins can manage bookings"
  on public.bookings for all
  using (public.is_admin());
