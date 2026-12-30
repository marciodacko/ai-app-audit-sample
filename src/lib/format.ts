export function money(cents: number) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(cents / 100);
}

function part(iso: string, options: Intl.DateTimeFormatOptions) {
  return new Intl.DateTimeFormat("en-US", options).format(new Date(iso));
}

/** "Thu, Dec 31, 3:30 PM" */
export function when(iso: string) {
  return part(iso, { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

/** "3:30 PM" */
export function clock(iso: string) {
  return part(iso, { hour: "numeric", minute: "2-digit" });
}

/** "Thu" */
export function weekday(iso: string) {
  return part(iso, { weekday: "short" });
}

/** "Dec 31" */
export function monthDay(iso: string) {
  return part(iso, { month: "short", day: "numeric" });
}

/** "Dec" */
export function monthName(iso: string) {
  return part(iso, { month: "short" });
}

/** "31" */
export function dayNumber(iso: string) {
  return part(iso, { day: "numeric" });
}

/** "Thursday, December 31" */
export function longDay(iso: string) {
  return part(iso, { weekday: "long", month: "long", day: "numeric" });
}

/** "Dec 29, 2026" */
export function shortDate(iso?: string | null) {
  return iso ? part(iso, { month: "short", day: "numeric", year: "numeric" }) : "never";
}

export type DayGroup<T> = { key: string; iso: string; items: T[] };

/** Group rows that are already sorted by time into one group per calendar day (local time). */
export function groupByDay<T>(rows: T[], getIso: (row: T) => string): DayGroup<T>[] {
  const groups: DayGroup<T>[] = [];
  for (const row of rows) {
    const iso = getIso(row);
    const key = new Date(iso).toDateString();
    const last = groups[groups.length - 1];
    if (last && last.key === key) last.items.push(row);
    else groups.push({ key, iso, items: [row] });
  }
  return groups;
}

export function statusLabel(status: string) {
  if (status === "confirmed") return "Confirmed";
  if (status === "completed") return "Done";
  if (status === "cancelled") return "Cancelled";
  if (status === "no_show") return "No-show";
  return status;
}
