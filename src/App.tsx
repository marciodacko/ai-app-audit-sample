import { Link, NavLink, Route, Routes } from "react-router-dom";
import { useAuth } from "./hooks/useAuth";
import Home from "./pages/Home";
import Salon from "./pages/Salon";
import Login from "./pages/Login";
import MyBookings from "./pages/MyBookings";
import Dashboard from "./pages/Dashboard";
import Admin from "./pages/Admin";

const navLink = "py-1 text-sm font-semibold decoration-2 underline-offset-8 sm:text-[0.95rem]";

function NavItem({ to, label }: { to: string; label: string }) {
  return (
    <NavLink
      to={to}
      className={({ isActive }) =>
        `${navLink} ${isActive ? "text-ink underline decoration-pen" : "text-ink-soft hover:text-ink"}`
      }
    >
      {label}
    </NavLink>
  );
}

export default function App() {
  const { session, profile, signOut } = useAuth();

  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b-2 border-ink">
        <div className="mx-auto flex w-full max-w-6xl flex-wrap items-baseline justify-between gap-x-8 gap-y-2 px-5 py-4">
          <Link to="/" className="flex items-baseline gap-2.5">
            <span className="text-xl font-extrabold tracking-tight">Grooming Bookings</span>
            <span className="rounded border border-rule-strong px-1.5 text-xs font-semibold text-ink-soft">demo</span>
          </Link>
          <nav className="flex flex-wrap items-baseline gap-x-5 gap-y-1 sm:gap-x-6">
            <NavItem to="/" label="Salons" />
            {session && <NavItem to="/my" label="My bookings" />}
            {session && <NavItem to="/dashboard" label="Salon dashboard" />}
            {profile?.role === "admin" && <NavItem to="/admin" label="Admin" />}
            {session ? (
              <button type="button" onClick={signOut} className={`${navLink} text-ink-soft hover:text-ink`}>
                Sign out
              </button>
            ) : (
              <Link to="/login" className={`${navLink} text-pen hover:underline`}>
                Sign in
              </Link>
            )}
          </nav>
        </div>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-5 py-10 sm:py-14">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/s/:slug" element={<Salon />} />
          <Route path="/login" element={<Login />} />
          <Route path="/my" element={<MyBookings />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/admin" element={<Admin />} />
        </Routes>
      </main>
      <footer className="mx-auto w-full max-w-6xl px-5 pb-8">
        <p className="border-t border-rule pt-4 text-sm text-ink-soft">
          Demo app with fictional data, built as the target of a sample security audit.
        </p>
      </footer>
    </div>
  );
}
