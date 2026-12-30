import { useEffect, useState } from "react";
import { supabaseAdmin } from "../integrations/supabase/admin";
import { useAuth } from "../hooks/useAuth";
import { PageTitle } from "../components/ui";
import { useToast } from "../components/Toast";
import { shortDate } from "../lib/format";

type AdminUser = { id: string; email?: string; created_at: string; last_sign_in_at?: string };

const th = "border-b-2 border-ink py-2 pr-6 text-left text-sm font-semibold";
const td = "border-b border-rule py-3 pr-6";

export default function Admin() {
  const { profile } = useAuth();
  const toast = useToast();
  const [users, setUsers] = useState<AdminUser[]>([]);
  const isAdmin = profile?.role === "admin";

  useEffect(() => {
    if (!isAdmin) return;
    // The admin API needs the service role key, so this page uses the admin client.
    supabaseAdmin.auth.admin.listUsers().then(({ data, error }) => {
      if (error) return toast(error.message, "error");
      setUsers(data.users);
    });
  }, [isAdmin, toast]);

  if (!isAdmin) return <p className="text-ink-soft">This page is for platform admins.</p>;

  return (
    <div>
      <PageTitle title="Accounts" subtitle={`${users.length} accounts on the platform.`} />
      <div className="overflow-x-auto">
        <table className="w-full">
          <thead>
            <tr>
              <th className={th}>E-mail</th>
              <th className={th}>Created</th>
              <th className={`${th} pr-0`}>Last sign-in</th>
            </tr>
          </thead>
          <tbody>
            {users.map((user) => (
              <tr key={user.id}>
                <td className={`${td} font-semibold`}>{user.email}</td>
                <td className={td}>{shortDate(user.created_at)}</td>
                <td className={`${td} pr-0`}>{shortDate(user.last_sign_in_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
