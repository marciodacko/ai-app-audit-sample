// Stripe webhook: marks a booking as paid when Stripe confirms the checkout.
// The booking id travels in `client_reference_id` (set on the Payment Link URL).
//
// This endpoint is public by design (verify_jwt is off): Stripe cannot send a
// Supabase token. What makes it safe is the signature check below.
import { createClient } from "@supabase/supabase-js";
import Stripe from "stripe";

const signingSecret = Deno.env.get("STRIPE_WEBHOOK_SECRET");
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

const supabase = createClient(
  Deno.env.get("SUPABASE_URL")!,
  Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!,
  { auth: { persistSession: false, autoRefreshToken: false } },
);

function reply(body: Record<string, unknown>, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

Deno.serve(async (req) => {
  if (req.method !== "POST") return reply({ error: "Method not allowed" }, 405);
  if (!signingSecret) {
    console.error("STRIPE_WEBHOOK_SECRET is not set: every event is refused");
    return reply({ error: "Webhook is not configured" }, 500);
  }

  // 1. Only Stripe can sign this exact body. Stripe's library also refuses
  //    a signature older than five minutes, which limits replays to that window
  //    (and step 4 makes a replay inside it harmless).
  const payload = await req.text();
  let event: Stripe.Event;
  try {
    event = await Stripe.webhooks.constructEventAsync(
      payload,
      req.headers.get("stripe-signature") ?? "",
      signingSecret,
    );
  } catch (error) {
    console.warn("Rejected webhook call:", error instanceof Error ? error.message : error);
    return reply({ error: "Invalid signature" }, 400);
  }

  if (
    event.type !== "checkout.session.completed" &&
    event.type !== "checkout.session.async_payment_succeeded"
  ) {
    return reply({ received: true });
  }
  const session = event.data.object as Stripe.Checkout.Session;

  // 2. The money has arrived (delayed payment methods complete later).
  if (session.payment_status !== "paid") {
    return reply({ received: true, settled: false });
  }

  // 3. The payment is for this booking and covers its price.
  const bookingId = session.client_reference_id ?? "";
  const { data: booking, error: readError } = UUID.test(bookingId)
    ? await supabase.from("bookings").select("id, price_cents").eq("id", bookingId).maybeSingle()
    : { data: null, error: null };
  if (readError) {
    console.error(`Event ${event.id}: could not read booking`, readError.message);
    return reply({ error: "Temporary failure" }, 500); // Stripe will retry
  }
  if (!booking || session.currency !== "usd" || session.amount_total !== booking.price_cents) {
    // A retry would not change the answer, so Stripe gets a 200 and a person gets a log line.
    console.warn(`Event ${event.id}: payment does not match booking "${bookingId}", left for review`);
    return reply({ received: true, settled: false });
  }

  // 4. A repeated event changes nothing: only an unpaid booking is updated.
  const { error: writeError } = await supabase
    .from("bookings")
    .update({ paid: true, paid_at: new Date().toISOString(), payment_ref: session.id })
    .eq("id", booking.id)
    .eq("paid", false);
  if (writeError) {
    console.error(`Event ${event.id}: could not update booking`, writeError.message);
    return reply({ error: "Temporary failure" }, 500);
  }

  return reply({ received: true, settled: true });
});
