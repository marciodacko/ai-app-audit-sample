-- Optional online payment: a salon can attach a Stripe Payment Link to a service.
-- The payment-webhook edge function marks the booking as paid when Stripe confirms the payment.

alter table public.services add column payment_link text;
alter table public.bookings add column payment_ref text;
