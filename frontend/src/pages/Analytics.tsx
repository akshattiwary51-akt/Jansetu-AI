import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import {
  Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { Alert, Card, Field, Loading, PageTitle, Select } from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { statusLabel } from "../lib/status";
import type { Workload } from "../lib/types";

interface Named { name: string; count: number }
interface Metrics {
  includes_simulated: boolean;
  simulated_count: number;
  totals: Record<"applications" | "pending" | "approved" | "rejected" | "overdue", number>;
  average_processing_hours: number | null;
  correction_rate: number | null;
  by_service: Named[];
  backlog_by_status: Named[];
  daily_submissions: { date: string; count: number }[];
  flags: { name: string; failed: number; review_required: number }[];
  documents: Named[];
  officer_workload: Workload[];
}

interface Series { key: string; label: string; color: string }
const BLUE: Series[] = [{ key: "count", label: "Count", color: "#257de0" }];
// Status colours, always paired with a text label in the legend and table.
const FLAGS: Series[] = [
  { key: "failed", label: "Failed", color: "#dc3c3d" },
  { key: "review_required", label: "Review required", color: "#fbb315" },
];

function Chart({ title, note, rows, category, series = BLUE, horizontal = false }: {
  title: string; note?: string; rows: object[]; category: string; series?: Series[];
  horizontal?: boolean;
}) {
  const data = rows as Record<string, string | number>[];
  const empty = !data.some((r) => series.some((s) => Number(r[s.key]) > 0));
  const axis = { tick: { fontSize: 12, fill: "#666666" }, stroke: "#c2c2c2" };
  return (
    <Card>
      <h2 className="font-semibold">{title}</h2>
      {note && <p className="text-xs text-slate-600">{note}</p>}
      {empty ? <p className="py-8 text-center text-sm text-slate-600">Nothing to count.</p> : (
        <>
          <ResponsiveContainer width="100%"
            height={horizontal ? Math.max(180, data.length * 38 + 50) : 240}>
            <BarChart data={data} layout={horizontal ? "vertical" : "horizontal"}
              margin={{ top: 12, right: 12 }}>
              <CartesianGrid stroke="#e7e7e7" horizontal={!horizontal} vertical={horizontal} />
              {horizontal ? (
                <>
                  <XAxis type="number" allowDecimals={false} {...axis} />
                  <YAxis type="category" dataKey={category} width={150} {...axis} />
                </>
              ) : (
                <>
                  <XAxis dataKey={category} minTickGap={24} {...axis} />
                  <YAxis allowDecimals={false} width={32} {...axis} />
                </>
              )}
              <Tooltip cursor={{ fill: "#f1f5f9" }} />
              {series.length > 1 && (
                <Legend formatter={(text) => <span className="text-slate-700">{text}</span>} />
              )}
              {series.map((s) => (
                <Bar key={s.key} dataKey={s.key} name={s.label} fill={s.color} maxBarSize={22}
                  radius={horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0]} isAnimationActive={false} />
              ))}
            </BarChart>
          </ResponsiveContainer>
          <details className="mt-2 text-sm">
            <summary className="cursor-pointer">Show as table</summary>
            <table className="mt-1 w-full text-left">
              <thead>
                <tr><th scope="col">Item</th>
                  {series.map((s) => <th key={s.key} scope="col">{s.label}</th>)}</tr>
              </thead>
              <tbody>
                {data.map((r) => (
                  <tr key={r[category]}><td>{r[category]}</td>
                    {series.map((s) => <td key={s.key}>{r[s.key]}</td>)}</tr>
                ))}
              </tbody>
            </table>
          </details>
        </>
      )}
    </Card>
  );
}

const sentence = (code: string) =>
  code.charAt(0) + code.slice(1).toLowerCase().replaceAll("_", " ");

const iso = (daysAgo: number) =>
  new Date(Date.now() - daysAgo * 86400000).toISOString().slice(0, 10);

export default function Analytics() {
  const [filters, setFilters] = useState({ from: iso(29), to: iso(0), department_id: "",
    include_simulated: false });
  const departments = useQuery({
    queryKey: ["departments"],
    queryFn: async () => (await api.get<{ items: { id: number; name: string }[] }>(
      "/admin/departments")).data.items,
  });
  const query = useQuery({
    queryKey: ["analytics", filters],
    queryFn: async () => (await api.get<Metrics>("/admin/analytics", { params: {
      from: filters.from || undefined, to: filters.to || undefined,
      department_id: filters.department_id || undefined,
      include_simulated: filters.include_simulated } })).data,
    placeholderData: keepPreviousData,
  });
  const m = query.data;
  const hours = m?.average_processing_hours;
  return (
    <>
      <PageTitle title="Analytics">
        Applications first submitted in the selected period (UTC dates).
      </PageTitle>
      <div className="mb-4 grid gap-3 sm:grid-cols-4">
        <Field label="From" type="date" value={filters.from}
          onChange={(e) => setFilters({ ...filters, from: e.target.value })} />
        <Field label="To" type="date" value={filters.to}
          onChange={(e) => setFilters({ ...filters, to: e.target.value })} />
        <Select label="Department" value={filters.department_id}
          onChange={(e) => setFilters({ ...filters, department_id: e.target.value })}>
          <option value="">All departments</option>
          {departments.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </Select>
        <label className="flex items-center gap-2 self-end pb-2 text-sm">
          <input type="checkbox" checked={filters.include_simulated}
            onChange={(e) => setFilters({ ...filters, include_simulated: e.target.checked })} />
          Include simulated demo data
        </label>
      </div>
      {query.isPending && <Loading />}
      {query.isError && <Alert>{errorMessage(query.error)}</Alert>}
      {m && (
        <>
          <Alert tone={m.includes_simulated ? "info" : "success"}>
            {m.includes_simulated
              ? `SIMULATED DATA INCLUDED: ${m.simulated_count} of ${m.totals.applications} `
                + "applications are made-up demo records, not real performance."
              : "Measured: computed only from applications recorded in this system."}
          </Alert>
          <dl className="my-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {([
              ["Applications", m.totals.applications],
              ["Pending", m.totals.pending],
              ["Approved", m.totals.approved],
              ["Rejected", m.totals.rejected],
              ["Past internal target", m.totals.overdue],
              ["Average time to decision", hours == null ? "—"
                : hours < 48 ? `${hours} h` : `${(hours / 24).toFixed(1)} days`],
              ["Needed a correction", m.correction_rate == null ? "—"
                : `${Math.round(m.correction_rate * 100)}%`],
            ] as const).map(([name, value]) => (
              <Card key={name} className="p-3">
                <dt className="text-sm text-slate-600">{name}</dt>
                <dd className="text-2xl font-bold">{value}</dd>
              </Card>
            ))}
          </dl>
          <div className="grid gap-4 lg:grid-cols-2">
            <Chart title="Applications by service" rows={m.by_service} category="name"
              horizontal />
            <Chart title="Submissions per day" rows={m.daily_submissions} category="date" />
            <Chart title="Backlog by status" category="name" horizontal
              rows={m.backlog_by_status.map((r) => ({ ...r, name: statusLabel(r.name) }))} />
            <Chart title="Pre-check flags" note="Latest report of each application."
              rows={m.flags} category="name" series={FLAGS} horizontal />
            <Chart title="Documents by status" category="name" horizontal
              note="All documents now in the vault; period and department filters do not apply."
              rows={m.documents.map((r) => ({ ...r, name: sentence(r.name) }))} />
            <Chart title="Officer workload" category="name" horizontal
              note="Open applications assigned today."
              rows={m.officer_workload.map((w) => ({ name: w.name, count: w.open }))} />
          </div>
        </>
      )}
    </>
  );
}
