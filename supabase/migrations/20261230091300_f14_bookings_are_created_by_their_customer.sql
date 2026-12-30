-- F-14: a salon owner could create bookings in any user's name, and any account
-- could make itself a salon owner.
--
-- "Owners can manage salon bookings" was a FOR ALL policy, so it also covered
-- INSERT and DELETE: the owner of a salon could put a booking into another
-- person's account. That person then counted as a customer of the salon, which
-- is what the profile policy added for F-07 looks at. "Users can create their
-- own salon" let every signed-in account become an owner, although no screen
-- of the app creates a salon.
--
-- Owners keep what the dashboard uses. They read and update the bookings of
-- their salon through the two "Staff can ..." policies, which have covered
-- owners and staff alike since F-04. A booking is created by its customer.

drop policy "Owners can manage salon bookings" on public.bookings;

-- Salons are added by the platform: "Admins can manage salons" stays. If owners
-- should sign up on their own one day, bring this policy back together with an
-- approval step, so that a new salon is not public the moment it is created.
drop policy "Users can create their own salon" on public.salons;
