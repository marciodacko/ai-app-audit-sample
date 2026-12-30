import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { supabase } from "../integrations/supabase/client";
import { useAuth } from "../hooks/useAuth";
import { Button, Field, PageTitle, TextArea } from "../components/ui";
import { useToast } from "../components/Toast";
import { clock, groupByDay, money, monthDay, weekday, when } from "../lib/format";

type SalonRow = { id: string; name: string; city: string | null; phone: string | null };
type Service = { id: string; name: string; duration_min: number; price_cents: number };
type Slot = { slot_id: string; starts_at: string; capacity: number; spots_left: number };

export default function Salon() {
  const { slug } = useParams();
  const { session, profile } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();

  const [salon, setSalon] = useState<SalonRow | null>(null);
  const [services, setServices] = useState<Service[]>([]);
  const [slots, setSlots] = useState<Slot[]>([]);
  const [serviceId, setServiceId] = useState("");
  const [slotId, setSlotId] = useState("");
  const [petName, setPetName] = useState("");
  const [petNotes, setPetNotes] = useState("");
  const [phone, setPhone] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    async function load() {
      const { data: salonRow } = await supabase.from("salons").select("id, name, city, phone").eq("slug", slug).single();
      if (!salonRow) return;
      setSalon(salonRow);
      const { data: serviceRows } = await supabase
        .from("services")
        .select("id, name, duration_min, price_cents")
        .eq("salon_id", salonRow.id)
        .eq("active", true)
        .order("price_cents");
      setServices(serviceRows ?? []);
      await loadSlots(salonRow.id);
    }
    load();
  }, [slug]);

  async function loadSlots(salonId: string) {
    const { data: slotRows } = await supabase
      .from("slot_availability")
      .select("slot_id, starts_at, capacity, spots_left")
      .eq("salon_id", salonId)
      .gte("starts_at", new Date().toISOString())
      .order("starts_at")
      .limit(12);
    setSlots(slotRows ?? []);
  }

  const service = services.find((item) => item.id === serviceId);
  const slot = slots.find((item) => item.slot_id === slotId);
  const slotIsFull = slot ? slot.spots_left <= 0 : false;
  const days = groupByDay(slots, (item) => item.starts_at);

  async function book() {
    if (!session) return navigate("/login");
    if (!salon || !service || !slot || !petName.trim()) {
      return toast("Pick a service and a time, and tell us your pet's name.", "error");
    }
    if (slot.spots_left <= 0) {
      return toast("This time is full. You can join the waitlist.", "error");
    }

    setSubmitting(true);

    let photoPath: string | null = null;
    if (file) {
      // A customer can write only inside the folder named after their own user id.
      const extension = (file.name.split(".").pop() ?? "").toLowerCase().replace(/[^a-z0-9]/g, "") || "jpg";
      photoPath = `${session.user.id}/${crypto.randomUUID()}.${extension}`;
      const { error: uploadError } = await supabase.storage.from("pet-photos").upload(photoPath, file);
      if (uploadError) {
        setSubmitting(false);
        return toast("The photo was not accepted. Use a JPEG, PNG or WebP image of up to 5 MB.", "error");
      }
    }

    // The server decides the price and checks that the time is still free,
    // so the answer has to be read: a refused booking must not look like a success.
    const { error } = await supabase.from("bookings").insert({
      salon_id: salon.id,
      slot_id: slot.slot_id,
      service_id: service.id,
      customer_id: session.user.id,
      pet_name: petName,
      pet_notes: petNotes,
      photo_path: photoPath,
    });

    setSubmitting(false);
    if (error) {
      await loadSlots(salon.id);
      return toast(
        error.message === "This time is full"
          ? "Someone just took the last spot at this time. Pick another time or join the waitlist."
          : `Your booking was not saved. ${error.message}.`,
        "error",
      );
    }
    toast("Booked! See you soon.");
    navigate("/my");
  }

  async function joinWaitlist() {
    if (!session) return navigate("/login");
    if (!salon || !slot || !petName.trim() || !phone.trim()) {
      return toast("Tell us your pet's name and a phone number.", "error");
    }
    const { error } = await supabase.from("waitlist").insert({
      slot_id: slot.slot_id,
      salon_id: salon.id,
      customer_id: session.user.id,
      contact_name: profile?.full_name ?? session.user.email,
      contact_phone: phone,
      pet_name: petName,
    });
    if (error) return toast(error.message, "error");
    toast("You're on the waitlist. The salon will call you if a spot opens.");
  }

  if (!salon) return <p className="text-ink-soft">Loading…</p>;

  return (
    <div>
      <PageTitle title={salon.name} subtitle={[salon.city, salon.phone].filter(Boolean).join(", ")} />

      <div className="grid gap-x-14 gap-y-12 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div>
          <section aria-labelledby="service-heading">
            <h2 id="service-heading" className="text-lg font-bold">
              Service
            </h2>
            <ul className="mt-3 border-t-2 border-ink" role="radiogroup" aria-labelledby="service-heading">
              {services.map((item) => {
                const selected = item.id === serviceId;
                return (
                  <li key={item.id} className="border-b border-rule">
                    <button
                      type="button"
                      role="radio"
                      aria-checked={selected}
                      onClick={() => setServiceId(item.id)}
                      className={`flex w-full items-baseline gap-3 px-2 py-3 text-left ${selected ? "bg-marker" : "hover:bg-marker-soft"}`}
                    >
                      <span className="font-semibold">{item.name}</span>
                      <span className={`text-sm ${selected ? "" : "text-ink-soft"}`}>{item.duration_min} min</span>
                      <span className="leader" aria-hidden="true" />
                      <span className="font-semibold">{money(item.price_cents)}</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </section>

          <section aria-labelledby="time-heading" className="mt-12">
            <h2 id="time-heading" className="text-lg font-bold">
              Time
            </h2>
            {days.length === 0 && <p className="mt-3 text-ink-soft">No open times in the next days.</p>}
            <div className="mt-3 grid grid-cols-2 gap-x-6 gap-y-8 sm:grid-cols-4">
              {days.map((day) => (
                <div key={day.key}>
                  <h3 className="border-b-2 border-ink px-2 pb-2">
                    <span className="font-bold">{weekday(day.iso)}</span>{" "}
                    <span className="text-ink-soft">{monthDay(day.iso)}</span>
                  </h3>
                  <ul>
                    {day.items.map((item) => {
                      const selected = item.slot_id === slotId;
                      const full = item.spots_left <= 0;
                      return (
                        <li key={item.slot_id} className="border-b border-rule">
                          <button
                            type="button"
                            aria-pressed={selected}
                            onClick={() => setSlotId(item.slot_id)}
                            className={`flex w-full items-baseline justify-between gap-2 px-2 py-2.5 text-left ${selected ? "bg-marker" : "hover:bg-marker-soft"}`}
                          >
                            <span className={`font-semibold ${full && !selected ? "text-ink-soft" : ""}`}>{clock(item.starts_at)}</span>
                            <span className={`text-sm ${selected ? "" : "text-ink-soft"}`}>
                              {full ? "Full" : `${item.spots_left} left`}
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              ))}
            </div>
          </section>
        </div>

        <aside className="lg:sticky lg:top-6 lg:self-start">
          <div className="rounded-lg border-2 border-ink p-5">
            <h2 className="text-lg font-bold">Your booking</h2>
            <div className="mt-4 space-y-4">
              <Field label="Pet's name" value={petName} onChange={(e) => setPetName(e.target.value)} />
              <TextArea
                label="Notes for the groomer"
                value={petNotes}
                onChange={(e) => setPetNotes(e.target.value)}
                rows={3}
                placeholder="Allergies, behavior, pickup instructions"
              />
              {!slotIsFull && (
                <div>
                  <span className="mb-1.5 block text-sm font-semibold">Photo (optional)</span>
                  <label className="inline-flex max-w-full cursor-pointer items-center rounded-md border border-rule-strong px-3 py-2 text-sm font-semibold hover:border-ink">
                    <span className="truncate">{file ? file.name : "Choose a photo"}</span>
                    <input
                      type="file"
                      accept="image/jpeg,image/png,image/webp"
                      className="sr-only"
                      onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                    />
                  </label>
                </div>
              )}
              {slotIsFull && (
                <Field
                  label="Phone for the waitlist"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  hint="The salon calls you if a spot opens."
                />
              )}
            </div>

            <div className="mt-5 border-t border-rule pt-4">
              {service ? (
                <p className="flex items-baseline justify-between gap-3 font-semibold">
                  <span>{service.name}</span>
                  <span>{money(service.price_cents)}</span>
                </p>
              ) : (
                <p className="text-ink-soft">Pick a service to see the price.</p>
              )}
              {slot && <p className="mt-1 text-ink-soft">{when(slot.starts_at)}</p>}
              {slotIsFull ? (
                <p className="mt-1 text-ink-soft">This time is full.</p>
              ) : (
                service && <p className="mt-1 text-ink-soft">You pay at the salon.</p>
              )}
            </div>

            {slotIsFull ? (
              <Button variant="outline" onClick={joinWaitlist} className="mt-5 w-full">
                Join waitlist
              </Button>
            ) : (
              <Button onClick={book} disabled={submitting} className="mt-5 w-full">
                {submitting ? "Booking…" : "Book now"}
              </Button>
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}
