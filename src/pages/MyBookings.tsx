import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { supabase } from "../integrations/supabase/client";
import { useAuth } from "../hooks/useAuth";
import { Button, Empty, Mark, PageTitle, StatusText } from "../components/ui";
import { useToast } from "../components/Toast";
import { clock, dayNumber, money, monthName, weekday } from "../lib/format";

type Booking = {
  id: string;
  pet_name: string;
  pet_notes: string | null;
  status: string;
  paid: boolean;
  price_cents: number;
  photo_path: string | null;
  slots: { starts_at: string } | null;
  services: { name: string; payment_link: string | null } | null;
  salons: { name: string } | null;
};

function startsAt(booking: Booking) {
  return booking.slots ? new Date(booking.slots.starts_at).getTime() : 0;
}

export default function MyBookings() {
  const { session } = useAuth();
  const toast = useToast();
  const [bookings, setBookings] = useState<Booking[]>([]);
  const userId = session?.user.id;

  const load = useCallback(async () => {
    if (!userId) return;
    const { data } = await supabase
      .from("bookings")
      .select(
        "id, pet_name, pet_notes, status, paid, price_cents, photo_path, slots(starts_at), services(name, payment_link), salons(name)",
      )
      .eq("customer_id", userId)
      .order("created_at", { ascending: false });
    setBookings((data as unknown as Booking[]) ?? []);
  }, [userId]);

  useEffect(() => {
    load();
  }, [load]);

  async function cancel(id: string) {
    const { error } = await supabase.from("bookings").update({ status: "cancelled" }).eq("id", id);
    if (error) return toast(error.message, "error");
    toast("Booking cancelled.");
    load();
  }

  if (!session) {
    return (
      <p className="text-ink-soft">
        <Link to="/login" className="font-semibold text-pen underline underline-offset-4">
          Sign in
        </Link>{" "}
        to see your bookings.
      </p>
    );
  }

  const now = Date.now();
  const upcoming = bookings
    .filter((booking) => booking.status === "confirmed" && startsAt(booking) >= now)
    .sort((a, b) => startsAt(a) - startsAt(b));
  const earlier = bookings.filter((booking) => !upcoming.includes(booking)).sort((a, b) => startsAt(b) - startsAt(a));

  function row(booking: Booking) {
    const iso = booking.slots?.starts_at;
    const cancelled = booking.status === "cancelled";
    const payOnline = !booking.paid && booking.services?.payment_link && booking.status === "confirmed";
    return (
      <li
        key={booking.id}
        className="grid grid-cols-[5.5rem_minmax(0,1fr)] items-start gap-x-6 gap-y-3 border-b border-rule py-5 sm:grid-cols-[5.5rem_minmax(0,1fr)_auto]"
      >
        <div className={cancelled ? "text-ink-soft" : ""}>
          {iso && (
            <>
              <div className="text-sm font-semibold">{monthName(iso)}</div>
              <div className="text-4xl leading-none font-extrabold tracking-tight">{dayNumber(iso)}</div>
              <div className="mt-1.5 text-sm text-ink-soft">
                {weekday(iso)} {clock(iso)}
              </div>
            </>
          )}
        </div>

        <div className="flex min-w-0 items-start gap-4">
          {booking.photo_path && (
            <img
              src={supabase.storage.from("pet-photos").getPublicUrl(booking.photo_path).data.publicUrl}
              alt={booking.pet_name}
              className="h-16 w-16 flex-none rounded-md object-cover"
            />
          )}
          <div className="min-w-0">
            <h3 className={`text-xl font-bold ${cancelled ? "text-ink-soft line-through" : ""}`}>
              {booking.pet_name}, {booking.services?.name}
            </h3>
            <p className="mt-0.5 text-ink-soft">{booking.salons?.name}</p>
            <p className="mt-2 flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <StatusText status={booking.status} />
              {booking.paid ? (
                <span className="text-ink-soft">Paid {money(booking.price_cents)}</span>
              ) : cancelled ? null : (
                <Mark>{money(booking.price_cents)} due at the salon</Mark>
              )}
            </p>
          </div>
        </div>

        <div className="col-start-2 flex flex-wrap gap-2 sm:col-start-3 sm:justify-end">
          {payOnline && (
            <a href={`${booking.services!.payment_link}?client_reference_id=${booking.id}`} target="_blank" rel="noreferrer">
              <Button variant="outline">Pay online</Button>
            </a>
          )}
          {booking.status === "confirmed" && (
            <Button variant="danger" onClick={() => cancel(booking.id)}>
              Cancel booking
            </Button>
          )}
        </div>
      </li>
    );
  }

  return (
    <div>
      <PageTitle title="My bookings" />
      {bookings.length === 0 && (
        <Empty>
          No bookings yet.{" "}
          <Link to="/" className="font-semibold text-pen underline underline-offset-4">
            Pick a salon
          </Link>{" "}
          to book your first one.
        </Empty>
      )}

      {upcoming.length > 0 && (
        <section aria-labelledby="upcoming-heading">
          <h2 id="upcoming-heading" className="border-b-2 border-ink pb-2 text-lg font-bold">
            Upcoming
          </h2>
          <ul>{upcoming.map(row)}</ul>
        </section>
      )}

      {earlier.length > 0 && (
        <section aria-labelledby="earlier-heading" className={upcoming.length > 0 ? "mt-12" : ""}>
          <h2 id="earlier-heading" className="border-b-2 border-ink pb-2 text-lg font-bold">
            Earlier
          </h2>
          <ul>{earlier.map(row)}</ul>
        </section>
      )}
    </div>
  );
}
