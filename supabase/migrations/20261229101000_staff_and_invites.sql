-- Salon staff: owners invite groomers by e-mail.
-- When the invited person signs up, the account is linked to the salon automatically.

create table public.salon_staff (
  id uuid primary key default gen_random_uuid(),
  salon_id uuid not null references public.salons (id) on delete cascade,
  email text not null,
  user_id uuid references auth.users (id) on delete set null,
  title text not null default 'Groomer',
  invited_at timestamptz not null default now(),
  unique (salon_id, email)
);

alter table public.salon_staff enable row level security;

create policy "Staff are viewable by everyone"
  on public.salon_staff for select
  using (true);

create policy "Owners can manage their staff"
  on public.salon_staff for all
  using (
    exists (
      select 1 from public.salons s
      where s.id = salon_staff.salon_id and s.owner_id = auth.uid()
    )
  );

create policy "Admins can manage staff"
  on public.salon_staff for all
  using (public.is_admin());

-- Link pending invites when the invited user signs up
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

  update public.salon_staff
  set user_id = new.id
  where lower(email) = lower(new.email)
    and user_id is null;

  return new;
end;
$$;

-- Staff can see and update the bookings of their salon
create policy "Staff can view salon bookings"
  on public.bookings for select
  using (
    exists (
      select 1 from public.salon_staff
      where user_id = auth.uid() and salon_id = salon_id
    )
  );

create policy "Staff can update salon bookings"
  on public.bookings for update
  using (
    exists (
      select 1 from public.salon_staff
      where user_id = auth.uid() and salon_id = salon_id
    )
  );
