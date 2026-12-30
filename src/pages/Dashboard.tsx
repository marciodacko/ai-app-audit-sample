import { useCallback, useEffect, useState, type FormEvent } from "react";
import { supabase } from "../integrations/supabase/client";
import { useAuth } from "../hooks/useAuth";
import { Button, Empty, Field, Mark, PageTitle, StatusText } from "../components/ui";
import { useToast } from "../components/Toast";
import { clock, groupByDay, longDay, money, when } from "../lib/format";

type SalonOption = { id: string; name: string; isOwner: boolean };
type BookingRow = {
  id: string;
  starts_at: string;
  service_name: string;
  pet_name: string;
  pet_notes: string | null;
  price_cents: number;
  status: string;
  paid: boolean;
  customer_name: string | null;
  customer_email: string | null;
  customer_phone: string | null;
};
type StaffRow = { id: string; email: string; user_id: string | null; title: string };
type WaitRow = {
  id: string;
  contact_name: string;
  contact_phone: string;
  pet_name: string;
  slots: { starts_at: string } | null;
};
type CustomerRow = { full_name: string; email: string; phone: string; bookings: number; total_spent_cents: number };
type ServiceRow = { id: string; name: string; price_cents: number; payment_link: string | null };

const TABS = ["Bookings", "Waitlist", "Team", "Customers", "Services"] as const;
type Tab = (typeof TABS)[number];

const th = "border-b-2 border-ink py-2 pr-6 text-left text-sm font-semibold";
const td = "border-b border-rule py-3 pr-6 align-top";

export default function Dashboard() {
  const { session } = useAuth();
  const toast = useToast();
  const userId = session?.user.id;

  const [salons, setSalons] = useState<SalonOption[]>([]);
  const [salonId, setSalonId] = useState("");
  const [tab, setTab] = useState<Tab>("Bookings");
  const [bookings, setBookings] = useState<BookingRow[]>([]);
  const [staff, setStaff] = useState<StaffRow[]>([]);
  const [waitlist, setWaitlist] = useState<WaitRow[]>([]);
  const [customers, setCustomers] = useState<CustomerRow[]>([]);
  const [services, setServices] = useState<ServiceRow[]>([]);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteTitle, setInviteTitle] = useState("Groomer");

  const salon = salons.find((item) => item.id === salonId);

  useEffect(() => {
    if (!userId) return;
    async function loadSalons() {
      const { data: owned } = await supabase.from("salons").select("id, name").eq("owner_id", userId);
      const { data: staffed } = await supabase.from("salon_staff").select("salon_id, salons(id, name)").eq("user_id", userId);
      const options: SalonOption[] = (owned ?? []).map((row) => ({ id: row.id, name: row.name, isOwner: true }));
      for (const row of (staffed as unknown as { salons: { id: string; name: string } | null }[]) ?? []) {
        if (row.salons && !options.some((option) => option.id === row.salons!.id)) {
          options.push({ id: row.salons.id, name: row.salons.name, isOwner: false });
        }
      }
      setSalons(options);
      if (options.length > 0) setSalonId(options[0].id);
    }
    loadSalons();
  }, [userId]);

  const load = useCallback(async () => {
    if (!salonId) return;
    if (tab === "Bookings") {
      const { data } = await supabase.from("booking_details").select("*").eq("salon_id", salonId).order("starts_at");
      setBookings(data ?? []);
    }
    if (tab === "Waitlist") {
      const { data } = await supabase
        .from("waitlist")
        .select("id, contact_name, contact_phone, pet_name, slots(starts_at)")
        .eq("salon_id", salonId)
        .order("created_at");
      setWaitlist((data as unknown as WaitRow[]) ?? []);
    }
    if (tab === "Team") {
      const { data } = await supabase.from("salon_staff").select("id, email, user_id, title").eq("salon_id", salonId).order("invited_at");
      setStaff(data ?? []);
    }
    if (tab === "Customers") {
      const { data, error } = await supabase.rpc("export_salon_customers", { p_salon_id: salonId });
      if (error) toast(error.message, "error");
      setCustomers(data ?? []);
    }
    if (tab === "Services") {
      const { data } = await supabase.from("services").select("id, name, price_cents, payment_link").eq("salon_id", salonId).order("price_cents");
      setServices(data ?? []);
    }
  }, [salonId, tab, toast]);

  useEffect(() => {
    load();
  }, [load]);

  async function updateBooking(id: string, changes: Record<string, unknown>) {
    const { error } = await supabase.from("bookings").update(changes).eq("id", id);
    if (error) return toast(error.message, "error");
    load();
  }

  async function invite(event: FormEvent) {
    event.preventDefault();
    const { error } = await supabase.from("salon_staff").insert({ salon_id: salonId, email: inviteEmail.trim(), title: inviteTitle });
    if (error) return toast(error.message, "error");
    toast("Invitation saved. They join the team when they sign up with this e-mail and confirm it.");
    setInviteEmail("");
    load();
  }

  async function savePaymentLink(id: string, link: string) {
    const { error } = await supabase.from("services").update({ payment_link: link.trim() || null }).eq("id", id);
    if (error) return toast(error.message, "error");
    toast("Payment link saved.");
  }

  function downloadCsv() {
    const header = "name,email,phone,bookings,total_spent";
    const rows = customers.map((row) =>
      [row.full_name, row.email, row.phone, row.bookings, (row.total_spent_cents / 100).toFixed(2)].join(","),
    );
    const blob = new Blob([[header, ...rows].join("\n")], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "customers.csv";
    link.click();
    URL.revokeObjectURL(url);
  }

  if (!session) return <p className="text-ink-soft">Sign in to open the salon dashboard.</p>;
  if (salons.length === 0) {
    return <p className="text-ink-soft">Your account is not linked to a salon yet.</p>;
  }

  const visibleTabs = TABS.filter((item) => salon?.isOwner || item === "Bookings" || item === "Waitlist");
  const days = groupByDay(bookings, (row) => row.starts_at);

  return (
    <div>
      <PageTitle
        title={salon?.name ?? "Salon dashboard"}
        subtitle={salon ? `Salon dashboard. You are signed in as ${salon.isOwner ? "the owner" : "staff"}.` : undefined}
        aside={
          salons.length > 1 && (
            <label className="text-sm font-semibold">
              Salon{" "}
              <select
                value={salonId}
                onChange={(e) => setSalonId(e.target.value)}
                className="ml-2 rounded-md border border-rule-strong bg-paper px-3 py-2 font-normal"
              >
                {salons.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
              </select>
            </label>
          )
        }
      />

      <div role="tablist" aria-label="Dashboard sections" className="flex gap-x-7 overflow-x-auto border-b border-rule">
        {visibleTabs.map((item) => (
          <button
            key={item}
            type="button"
            role="tab"
            aria-selected={item === tab}
            onClick={() => setTab(item)}
            className={`border-b-[3px] pb-2.5 font-semibold whitespace-nowrap ${
              item === tab ? "border-pen text-ink" : "border-transparent text-ink-soft hover:text-ink"
            }`}
          >
            {item}
          </button>
        ))}
      </div>

      {tab === "Bookings" && (
        <div>
          {days.length === 0 && (
            <div className="mt-8">
              <Empty>No bookings yet. They appear here as soon as a customer books.</Empty>
            </div>
          )}
          {days.map((day) => (
            <section key={day.key} className="mt-9">
              <h2 className="flex items-baseline justify-between gap-4 border-b-2 border-ink pb-2">
                <span className="text-lg font-bold">{longDay(day.iso)}</span>
                <span className="text-sm text-ink-soft">
                  {day.items.length} {day.items.length === 1 ? "booking" : "bookings"}
                </span>
              </h2>
              <ul>
                {day.items.map((row) => {
                  const cancelled = row.status === "cancelled";
                  return (
                    <li
                      key={row.id}
                      className="grid grid-cols-[5.5rem_minmax(0,1fr)] gap-x-6 gap-y-2 border-b border-rule py-4 lg:grid-cols-[5.5rem_minmax(0,1.5fr)_minmax(0,1fr)_8.5rem_15.5rem]"
                    >
                      <div className={`font-bold ${cancelled ? "text-ink-soft" : ""}`}>{clock(row.starts_at)}</div>
                      <div className="min-w-0">
                        <p className={cancelled ? "text-ink-soft line-through" : ""}>
                          <span className="font-bold">{row.pet_name}</span>, {row.service_name}
                        </p>
                        {row.pet_notes && <p className="mt-1 text-sm text-ink-soft">{row.pet_notes}</p>}
                      </div>
                      <div className="col-start-2 min-w-0 lg:col-start-3">
                        <p>{row.customer_name}</p>
                        <p className="text-sm text-ink-soft">{row.customer_phone}</p>
                      </div>
                      <div className="col-start-2 lg:col-start-4">
                        <p>
                          <StatusText status={row.status} />
                        </p>
                        <p className="mt-1 text-sm">
                          {row.paid ? <span className="text-ink-soft">Paid</span> : <Mark>{money(row.price_cents)} due</Mark>}
                        </p>
                      </div>
                      <div className="col-start-2 flex flex-wrap items-start gap-1.5 lg:col-start-5 lg:justify-end">
                        {!row.paid && (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => updateBooking(row.id, { paid: true, paid_at: new Date().toISOString() })}
                          >
                            Mark paid
                          </Button>
                        )}
                        {row.status === "confirmed" && (
                          <>
                            <Button size="sm" variant="outline" onClick={() => updateBooking(row.id, { status: "completed" })}>
                              Done
                            </Button>
                            <Button size="sm" variant="danger" onClick={() => updateBooking(row.id, { status: "no_show" })}>
                              No-show
                            </Button>
                          </>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
        </div>
      )}

      {tab === "Waitlist" && (
        <div className="mt-8">
          {waitlist.length === 0 ? (
            <Empty>Nobody is waiting. Customers can join the waitlist when a time is full.</Empty>
          ) : (
            <table className="w-full">
              <thead>
                <tr>
                  <th className={th}>Wants</th>
                  <th className={th}>Customer</th>
                  <th className={th}>Pet</th>
                  <th className={th}>Phone</th>
                </tr>
              </thead>
              <tbody>
                {waitlist.map((row) => (
                  <tr key={row.id}>
                    <td className={`${td} font-semibold`}>{row.slots ? when(row.slots.starts_at) : ""}</td>
                    <td className={td}>{row.contact_name}</td>
                    <td className={td}>{row.pet_name}</td>
                    <td className={td}>{row.contact_phone}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {tab === "Team" && (
        <div className="mt-8 grid gap-x-14 gap-y-10 lg:grid-cols-[minmax(0,1fr)_22rem]">
          <table className="w-full self-start">
            <thead>
              <tr>
                <th className={th}>E-mail</th>
                <th className={th}>Title</th>
                <th className={th}>Account</th>
              </tr>
            </thead>
            <tbody>
              {staff.map((row) => (
                <tr key={row.id}>
                  <td className={`${td} font-semibold`}>{row.email}</td>
                  <td className={td}>{row.title}</td>
                  <td className={td}>{row.user_id ? "Active" : <Mark>Invited, not signed up yet</Mark>}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <form onSubmit={invite} className="space-y-4 rounded-lg border-2 border-ink p-5">
            <h2 className="text-lg font-bold">Invite a team member</h2>
            <Field label="E-mail" type="email" value={inviteEmail} onChange={(e) => setInviteEmail(e.target.value)} required />
            <Field label="Title" value={inviteTitle} onChange={(e) => setInviteTitle(e.target.value)} />
            <Button type="submit" className="w-full">
              Save invitation
            </Button>
          </form>
        </div>
      )}

      {tab === "Customers" && (
        <div className="mt-8">
          <div className="mb-4 flex flex-wrap items-baseline justify-between gap-3">
            <p className="text-ink-soft">
              {customers.length} {customers.length === 1 ? "customer" : "customers"}
            </p>
            <Button variant="outline" onClick={downloadCsv}>
              Download CSV
            </Button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr>
                  <th className={th}>Name</th>
                  <th className={th}>E-mail</th>
                  <th className={th}>Phone</th>
                  <th className={`${th} text-right`}>Bookings</th>
                  <th className={`${th} pr-0 text-right`}>Paid so far</th>
                </tr>
              </thead>
              <tbody>
                {customers.map((row) => (
                  <tr key={row.email}>
                    <td className={`${td} font-semibold`}>{row.full_name}</td>
                    <td className={td}>{row.email}</td>
                    <td className={`${td} whitespace-nowrap`}>{row.phone}</td>
                    <td className={`${td} text-right`}>{row.bookings}</td>
                    <td className={`${td} pr-0 text-right`}>{money(row.total_spent_cents)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "Services" && (
        <div className="mt-8 max-w-3xl">
          <p className="mb-4 text-ink-soft">
            Paste a Stripe Payment Link next to a service to let customers pay online. Without a link, they pay at the salon.
          </p>
          <ul className="border-t-2 border-ink">
            {services.map((row) => (
              <li key={row.id} className="grid gap-x-6 gap-y-2 border-b border-rule py-3 sm:grid-cols-[14rem_minmax(0,1fr)] sm:items-center">
                <p className="flex items-baseline justify-between gap-3">
                  <span className="font-semibold">{row.name}</span>
                  <span>{money(row.price_cents)}</span>
                </p>
                <input
                  aria-label={`Payment link for ${row.name}`}
                  defaultValue={row.payment_link ?? ""}
                  placeholder="https://buy.stripe.com/..."
                  onBlur={(e) => savePaymentLink(row.id, e.target.value)}
                  className="w-full rounded-md border border-rule-strong bg-paper px-3 py-2 placeholder:text-ink-soft/70 focus:border-pen"
                />
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
