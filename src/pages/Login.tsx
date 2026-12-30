import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { supabase } from "../integrations/supabase/client";
import { Button, Field } from "../components/ui";
import { useToast } from "../components/Toast";

export default function Login() {
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();
  const toast = useToast();

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    if (mode === "signin") {
      const { error } = await supabase.auth.signInWithPassword({ email, password });
      setBusy(false);
      if (error) return toast(error.message, "error");
    } else {
      const { data, error } = await supabase.auth.signUp({
        email,
        password,
        options: { data: { full_name: fullName, phone } },
      });
      setBusy(false);
      if (error) return toast(error.message, "error");
      if (!data.session) {
        // The account exists but cannot be used until the address is confirmed.
        setMode("signin");
        return toast("Check your e-mail and open the link we sent to confirm your address. Then sign in.");
      }
      toast("Welcome! Your account is ready.");
    }
    navigate("/");
  }

  return (
    <div className="max-w-sm">
      <h1 className="text-4xl leading-tight font-extrabold tracking-tight">
        {mode === "signin" ? "Sign in" : "Create your account"}
      </h1>
      <form onSubmit={submit} className="mt-8 space-y-4">
        {mode === "signup" && (
          <>
            <Field label="Full name" value={fullName} onChange={(e) => setFullName(e.target.value)} required />
            <Field label="Phone" value={phone} onChange={(e) => setPhone(e.target.value)} />
          </>
        )}
        <Field label="E-mail" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        <Field
          label="Password"
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
          minLength={mode === "signup" ? 10 : undefined}
          hint={mode === "signup" ? "At least 10 characters." : undefined}
          autoComplete={mode === "signup" ? "new-password" : "current-password"}
        />
        <Button type="submit" disabled={busy} className="w-full">
          {mode === "signin" ? "Sign in" : "Create account"}
        </Button>
      </form>
      <p className="mt-6 border-t border-rule pt-4 text-ink-soft">
        {mode === "signin" ? "New here?" : "Already have an account?"}{" "}
        <Button variant="link" onClick={() => setMode(mode === "signin" ? "signup" : "signin")}>
          {mode === "signin" ? "Create an account" : "Sign in"}
        </Button>
      </p>
    </div>
  );
}
