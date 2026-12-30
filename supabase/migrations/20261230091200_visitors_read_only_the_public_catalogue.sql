-- Hardening. Not a finding by itself, but the reason F-03 was reachable.
--
-- In this project every new table in the public schema is granted to the
-- "anon" role (visitors who are not signed in) by default, so a table that
-- ships without row-level security is open to the internet.
--
-- After this migration a visitor can read the public catalogue and nothing
-- else, and a new table stays closed to visitors until someone grants it.

revoke all on all tables in schema public from anon;
revoke all on all sequences in schema public from anon;

grant select
  on public.salons, public.services, public.slots, public.slot_availability
  to anon;

alter default privileges for role postgres in schema public
  revoke all on tables from anon;
alter default privileges for role postgres in schema public
  revoke all on sequences from anon;
