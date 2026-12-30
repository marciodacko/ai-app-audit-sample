import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { supabase } from "../integrations/supabase/client";

type Salon = { id: string; name: string; slug: string; city: string | null; phone: string | null };

export default function Home() {
  const [salons, setSalons] = useState<Salon[]>([]);

  useEffect(() => {
    supabase
      .from("salons")
      .select("id, name, slug, city, phone")
      .order("name")
      .then(({ data }) => setSalons(data ?? []));
  }, []);

  return (
    <div>
      <h1 className="text-5xl leading-none font-extrabold tracking-tight sm:text-7xl">Book a groom.</h1>
      <p className="mt-5 max-w-xl text-lg text-ink-soft">Pick a salon to see its services and open times.</p>

      <ul className="mt-12 border-t-2 border-ink">
        {salons.map((salon) => (
          <li key={salon.id} className="border-b border-rule">
            <Link
              to={`/s/${salon.slug}`}
              className="group grid items-baseline gap-x-8 gap-y-1 py-6 sm:grid-cols-[minmax(0,1fr)_9rem_10rem_auto]"
            >
              <span className="text-2xl font-bold tracking-tight group-hover:text-pen sm:text-3xl">{salon.name}</span>
              <span className="text-ink-soft">{salon.city}</span>
              <span className="text-ink-soft">{salon.phone}</span>
              <span className="font-semibold text-pen underline-offset-4 group-hover:underline">See times</span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
