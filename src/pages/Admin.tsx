import { useEffect, useState } from "react";
import { supabase } from "../integrations/supabase/client";
import { useAuth } from "../hooks/useAuth";
import { PageTitle } from "../components/ui";
import { useToast } from "../components/Toast";
import { shortDate } from "../lib/format";

type Account = { id: string; email: string | null; full_name: string | null; role: string; created_at: string };

const th = "border-b-2 border-ink py-2 pr-6 text-left text-sm font-semibold";
const td = "border-b border-rule py-3 pr-6";

export default function Admin() {
  const { profile } = useAuth();
  const toast = useToast();
  const [accounts, setAccounts] = useState<Account[]>([]);
  const isAdmin = profile?.role === "admin";

  useEffect(() => {
    if (!isAdmin) return;
    // Read with the admin's own session. Row-level security lets admins see every
    // profile, so no privileged key is needed in the browser. Hiding this page is
    // a convenience: the database is what refuses everyone else.
    supabase
      .from("profiles")
      .select("id, email, full_name, role, created_at")
      .order("created_at", { ascending: false })
      .then(({ data, error }) => {
        if (error) return toast(error.message, "error");
        setAccounts(data ?? []);
      });
  }, [isAdmin, toast]);

  if (!isAdmin) return <p className="text-ink-soft">This page is for platform admins.</p>;

  return (
    <div>
      <PageTitle title="Accounts" subtitle={`${accounts.length} accounts on the platform.`} />
      <div className="overflow-x-auto">
        <table className="w-full">
          <thead>
            <tr>
              <th className={th}>Name</th>
              <th className={th}>E-mail</th>
              <th className={th}>Role</th>
              <th className={`${th} pr-0`}>Created</th>
            </tr>
          </thead>
          <tbody>
            {accounts.map((account) => (
              <tr key={account.id}>
                <td className={`${td} font-semibold`}>{account.full_name}</td>
                <td className={td}>{account.email}</td>
                <td className={td}>{account.role}</td>
                <td className={`${td} pr-0`}>{shortDate(account.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
