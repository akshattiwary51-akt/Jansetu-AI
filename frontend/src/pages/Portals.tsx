import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Alert, Button, Card, Empty, Field, Loading, PageTitle } from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { Consents } from "./Vault";
import type { Page, User } from "../lib/types";
import { useSession } from "../store/session";

export function CitizenHome() {
  const user = useSession((s) => s.user)!;
  return (
    <>
      <PageTitle title={`Welcome, ${user.full_name}`}>Your citizen dashboard.</PageTitle>
      <div className="grid gap-4 sm:grid-cols-2">
        {[
          ["Ask the assistant", "/citizen/assistant", "Start a conversation"],
          ["Find a service", "/services", "Open the catalogue"],
          ["Your applications", "/citizen/applications", "Track progress"],
          ["Document vault", "/citizen/documents", "Upload and manage"],
          ["Profile and consent", "/citizen/profile", "Update details"],
        ].map(([title, to, action]) => (
          <Card key={to}><h2 className="font-semibold">{title}</h2>
            <Link to={to} className="mt-2 inline-block underline">{action}</Link>
          </Card>
        ))}
      </div>
    </>
  );
}

export function AdminHome() {
  const links = [
    ["/admin/analytics", "Analytics"],
    ["/admin/users", "Users and officers"],
    ["/admin/departments", "Departments"],
    ["/admin/services", "Services and rules"],
    ["/admin/policies", "Policy documents"],
    ["/admin/audit", "Audit log"],
  ];
  return (
    <>
      <PageTitle title="Administration" />
      <div className="grid gap-4 sm:grid-cols-3">
        {links.map(([to, name]) => (
          <Card key={to}><Link to={to} className="font-semibold underline">{name}</Link></Card>
        ))}
      </div>
    </>
  );
}

export function Profile() {
  const user = useSession((s) => s.user)!;
  const [form, setForm] = useState({
    full_name: user.full_name,
    phone: user.profile?.phone ?? "",
    address: user.profile?.address ?? "",
    date_of_birth: user.profile?.date_of_birth ?? "",
  });
  const save = useMutation({
    mutationFn: async () =>
      (await api.patch<{ user: User }>("/me", {
        full_name: form.full_name,
        phone: form.phone || null,
        address: form.address || null,
        date_of_birth: form.date_of_birth || null,
      })).data.user,
    onSuccess: (updated) => useSession.getState().setUser(updated),
  });
  const bind = (key: keyof typeof form) => ({
    value: form[key],
    onChange: (e: React.ChangeEvent<HTMLInputElement>) => {
      save.reset();
      setForm({ ...form, [key]: e.target.value });
    },
  });
  return (
    <div className="max-w-xl">
      <PageTitle title="Profile and consent">{user.email}</PageTitle>
      <Card>
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
          {save.isError && <Alert>{errorMessage(save.error)}</Alert>}
          {save.isSuccess && <Alert tone="success">Profile saved.</Alert>}
          <Field label="Full name" required {...bind("full_name")} />
          <Field label="Phone" type="tel" {...bind("phone")} />
          <Field label="Address" {...bind("address")} />
          <Field label="Date of birth" type="date" {...bind("date_of_birth")} />
          <Button type="submit" disabled={save.isPending}>Save</Button>
        </form>
      </Card>
      <Consents />
    </div>
  );
}

function PagedTable<T extends { id: number }>({ path, head, row }:
  { path: string; head: string[]; row: (item: T) => ReactNode }) {
  const [page, setPage] = useState(1);
  const query = useQuery({
    queryKey: [path, page],
    queryFn: async () => (await api.get<Page<T>>(path, { params: { page } })).data,
    placeholderData: keepPreviousData,
  });
  if (query.isPending) return <Loading />;
  if (query.isError) return <Alert>{errorMessage(query.error)}</Alert>;
  if (!query.data.total) return <Empty>Nothing to show yet.</Empty>;
  const pages = Math.ceil(query.data.total / 20);
  return (
    <>
      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-100">
            <tr>{head.map((h) => <th key={h} scope="col" className="px-3 py-2">{h}</th>)}</tr>
          </thead>
          <tbody className="[&_td]:px-3 [&_td]:py-2">{query.data.items.map(row)}</tbody>
        </table>
      </div>
      <div className="mt-3 flex items-center gap-3 text-sm">
        <Button variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>
          Previous
        </Button>
        <span>Page {page} of {pages}</span>
        <Button variant="outline" disabled={page >= pages} onClick={() => setPage(page + 1)}>
          Next
        </Button>
      </div>
    </>
  );
}

export function AdminUsers() {
  const me = useSession((s) => s.user)!;
  const client = useQueryClient();
  const refresh = () => client.invalidateQueries({ queryKey: ["/admin/users"] });
  const blank = { full_name: "", email: "", password: "", employee_code: "", department_id: "" };
  const [form, setForm] = useState(blank);
  const departments = useQuery({
    queryKey: ["departments"],
    queryFn: async () => (await api.get<Page<{ id: number; name: string }>>(
      "/admin/departments", { params: { page_size: 100 } })).data.items,
  });
  const create = useMutation({
    mutationFn: () => api.post("/admin/users",
      { ...form, role: "OFFICER", department_id: Number(form.department_id) }),
    onSuccess: () => { setForm(blank); void refresh(); },
  });
  const toggle = useMutation({
    mutationFn: (u: User) => api.patch(`/admin/users/${u.id}`, { is_active: !u.is_active }),
    onSuccess: refresh,
  });
  const bind = (key: keyof typeof form) => ({
    value: form[key],
    required: true,
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
      setForm({ ...form, [key]: e.target.value }),
  });
  return (
    <>
      <PageTitle title="Users and officers" />
      <Card className="mb-6">
        <h2 className="mb-3 font-semibold">Add an officer</h2>
        <form className="grid gap-3 sm:grid-cols-2" onSubmit={(e: FormEvent) => {
          e.preventDefault(); create.mutate();
        }}>
          <Field label="Full name" {...bind("full_name")} />
          <Field label="Email" type="email" {...bind("email")} />
          <Field label="Temporary password" type="password" autoComplete="new-password"
            {...bind("password")} />
          <Field label="Employee code" {...bind("employee_code")} />
          <label className="text-sm font-medium">Department
            <select className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2"
              {...bind("department_id")}>
              <option value="">Select…</option>
              {departments.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
          </label>
          <div className="self-end"><Button type="submit" disabled={create.isPending}>
            Create officer</Button></div>
        </form>
        <div className="mt-3 space-y-2">
          {create.isError && <Alert>{errorMessage(create.error)}</Alert>}
          {create.isSuccess && <Alert tone="success">Officer created.</Alert>}
          {departments.isError && <Alert>{errorMessage(departments.error)}</Alert>}
          {toggle.isError && <Alert>{errorMessage(toggle.error)}</Alert>}
        </div>
      </Card>
      <PagedTable<User> path="/admin/users" head={["Name", "Email", "Role", "Status", "Action"]}
        row={(u) => (
          <tr key={u.id} className="border-t border-slate-100">
            <td>{u.full_name}</td><td>{u.email}</td><td>{u.role}</td>
            <td>{u.is_active ? "Active" : "Disabled"}</td>
            <td>{u.id !== me.id && (
              <Button variant="outline" disabled={toggle.isPending} onClick={() => toggle.mutate(u)}>
                {u.is_active ? "Disable" : "Enable"}
              </Button>)}
            </td>
          </tr>
        )} />
    </>
  );
}

interface Audit {
  id: number; actor_id: number | null; action: string; target: string | null;
  ip_address: string | null; created_at: string;
}

export function AuditLogs() {
  return (
    <>
      <PageTitle title="Audit log">Newest first.</PageTitle>
      <PagedTable<Audit> path="/admin/audit-logs" head={["Time", "Action", "Actor", "Target", "IP"]}
        row={(a) => (
          <tr key={a.id} className="border-t border-slate-100">
            <td>{new Date(a.created_at).toLocaleString()}</td><td>{a.action}</td>
            <td>{a.actor_id ?? "—"}</td><td>{a.target ?? "—"}</td><td>{a.ip_address ?? "—"}</td>
          </tr>
        )} />
    </>
  );
}
