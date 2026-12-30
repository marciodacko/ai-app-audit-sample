-- F-02: a user could make themselves admin by editing profiles.role.
--
-- Row-level security decides which ROWS a user may write, not which columns.
-- "Users can update their own profile" let a user rewrite their whole row,
-- role included. Column privileges close that: through the API a signed-in
-- user can change their name and phone, and nothing else on a profile.
-- Roles are assigned on the server (SQL editor or a server-side function).

revoke insert, update on table public.profiles from anon, authenticated;
grant update (full_name, phone) on table public.profiles to authenticated;

-- Profiles are created by the sign-up trigger, never by the browser.
drop policy "Users can insert their own profile" on public.profiles;

drop policy "Users can update their own profile" on public.profiles;
create policy "Users can update their own profile"
  on public.profiles for update
  to authenticated
  using ((select auth.uid()) = id)
  with check ((select auth.uid()) = id);
