-- F-09: a pending staff invitation was claimed by whoever signed up with that e-mail.
--
-- The sign-up trigger linked the new account to the salon straight away, and
-- the project did not ask people to confirm their e-mail address. So typing an
-- invited address into the sign-up form was enough to become staff.
--
-- Now the link is made only once the address is confirmed. This migration is
-- half of the fix: e-mail confirmation must also be switched on in the project
-- (supabase/config.jsonc: auth.email.enable_confirmations). With confirmation
-- off, the auth server marks every new account as confirmed.

create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.profiles (id, email, full_name, phone)
  values (
    new.id,
    new.email,
    new.raw_user_meta_data ->> 'full_name',
    new.raw_user_meta_data ->> 'phone'
  );

  -- Accounts that are created already confirmed (for example by an admin).
  if new.email_confirmed_at is not null then
    update public.salon_staff
    set user_id = new.id
    where lower(email) = lower(new.email)
      and user_id is null;
  end if;

  return new;
end;
$$;

create function private.link_staff_invitations()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  update public.salon_staff
  set user_id = new.id
  where lower(email) = lower(new.email)
    and user_id is null;
  return new;
end;
$$;

create trigger on_auth_user_email_confirmed
  after update of email_confirmed_at on auth.users
  for each row
  when (old.email_confirmed_at is null and new.email_confirmed_at is not null)
  execute function private.link_staff_invitations();
