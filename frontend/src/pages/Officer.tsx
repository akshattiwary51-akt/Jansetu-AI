import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  Alert, Button, Card, Empty, Field, Loading, PageTitle, Select, TextArea,
} from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { statusLabel } from "../lib/status";
import type { QueueItem, ReviewDetail, Workload } from "../lib/types";
import { useSession } from "../store/session";
import { CATEGORIES, Preview } from "./Vault";

const PRIORITY = ["Normal", "Needs attention", "Urgent"];
const RESULT = {
  passed: ["Passed", "border-green-600"],
  failed: ["Failed", "border-red-600"],
  review_required: ["Review required", "border-amber-500"],
};
const DECISIONS: Record<string, string> = {
  APPROVED: "Approve",
  REJECTED: "Reject",
  CORRECTION_REQUIRED: "Request correction",
};
const QUEUE_STATUSES = ["OFFICER_REVIEW", "AI_VERIFICATION", "CORRECTION_REQUIRED", "APPROVED",
  "REJECTED", "COMPLETED"];
const when = (value: string) => new Date(value).toLocaleString();

interface Summary {
  counts: Record<string, number>;
  workload: Workload[];
  services: { slug: string; name: string }[];
}

const useSummary = () => useQuery({
  queryKey: ["officer-summary"],
  queryFn: async () => (await api.get<Summary>("/officer/summary")).data,
  refetchInterval: 30000,
});

export function OfficerQueue() {
  const user = useSession((s) => s.user)!;
  const [filters, setFilters] = useState({ status: "", service: "", assigned: "", from: "",
    to: "" });
  const [page, setPage] = useState(1);
  const summary = useSummary();
  const query = useQuery({
    queryKey: ["officer-queue", filters, page],
    queryFn: async () => (await api.get<{ items: QueueItem[]; total: number }>(
      "/officer/applications", { params: { page,
        ...Object.fromEntries(Object.entries(filters).filter(([, v]) => v)) } })).data,
    refetchInterval: 30000,
    placeholderData: keepPreviousData,
  });
  const set = (key: keyof typeof filters, value: string) => {
    setFilters({ ...filters, [key]: value });
    setPage(1);
  };
  const counts = summary.data?.counts ?? {};
  const tiles: [string, number][] = [
    ["Awaiting review", counts.OFFICER_REVIEW ?? 0],
    ["Waiting for citizen", counts.CORRECTION_REQUIRED ?? 0],
    ["Approved", counts.APPROVED ?? 0],
    ["Rejected", counts.REJECTED ?? 0],
    ["Completed", counts.COMPLETED ?? 0],
  ];
  const pages = Math.max(1, Math.ceil((query.data?.total ?? 0) / 20));
  return (
    <>
      <PageTitle title="Officer workspace">
        {user.officer?.department} · {user.officer?.employee_code}
      </PageTitle>
      {summary.isError && <Alert>{errorMessage(summary.error)}</Alert>}
      {summary.data && (
        <dl className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-5">
          {tiles.map(([name, value]) => (
            <Card key={name} className="p-3">
              <dt className="text-sm text-slate-600">{name}</dt>
              <dd className="text-2xl font-bold">{value}</dd>
            </Card>
          ))}
        </dl>
      )}
      <div className="mb-4 grid gap-3 sm:grid-cols-5">
        <Select label="Status" value={filters.status}
          onChange={(e) => set("status", e.target.value)}>
          <option value="">All</option>
          {QUEUE_STATUSES.map((s) => <option key={s} value={s}>{statusLabel(s)}</option>)}
        </Select>
        <Select label="Service" value={filters.service}
          onChange={(e) => set("service", e.target.value)}>
          <option value="">All</option>
          {summary.data?.services.map((s) => <option key={s.slug} value={s.slug}>{s.name}</option>)}
        </Select>
        <Select label="Assignment" value={filters.assigned}
          onChange={(e) => set("assigned", e.target.value)}>
          <option value="">Anyone</option>
          <option value="me">Assigned to me</option>
          <option value="none">Unassigned</option>
        </Select>
        <Field label="Submitted from" type="date" value={filters.from}
          onChange={(e) => set("from", e.target.value)} />
        <Field label="Submitted to" type="date" value={filters.to}
          onChange={(e) => set("to", e.target.value)} />
      </div>
      {query.isPending && <Loading />}
      {query.isError && <Alert>{errorMessage(query.error)}</Alert>}
      {query.data?.total === 0 && <Empty>No applications match.</Empty>}
      <ul className="space-y-2">
        {query.data?.items.map((a) => (
          <li key={a.id}>
            <Card className="flex flex-wrap items-center gap-3 p-3 text-sm">
              <Link to={`/officer/applications/${a.id}`} className="font-semibold underline">
                {a.reference}
              </Link>
              <span className="mr-auto">{a.service_name}</span>
              {a.missing_documents.length > 0 && (
                <span className="font-semibold text-red-700">Missing documents</span>
              )}
              <span>{a.assigned_to_me ? "Assigned to you" : a.assigned_to ?? "Unassigned"}</span>
              {a.escalated && <span className="font-semibold text-red-700">Overdue</span>}
              <span>{a.completeness ?? "not checked"}</span>
              <span>{PRIORITY[a.priority] ?? a.priority}</span>
              <span className="font-semibold">{statusLabel(a.status)}</span>
            </Card>
          </li>
        ))}
      </ul>
      {pages > 1 && (
        <div className="mt-3 flex items-center gap-3 text-sm">
          <Button variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>
            Previous</Button>
          <span>Page {page} of {pages}</span>
          <Button variant="outline" disabled={page >= pages} onClick={() => setPage(page + 1)}>
            Next</Button>
        </div>
      )}
      {summary.data && (
        <Card className="mt-6 max-w-md text-sm">
          <h2 className="text-base font-semibold">Department workload</h2>
          <table className="mt-2 w-full text-left">
            <thead><tr><th scope="col">Officer</th><th scope="col">Open applications</th></tr></thead>
            <tbody>
              {summary.data.workload.map((w) => (
                <tr key={w.officer_id}><td>{w.name}</td><td>{w.open}</td></tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </>
  );
}

type Act = (path: string, body: object) => void;

function Handling({ a, act, busy }: { a: ReviewDetail; act: Act; busy: boolean }) {
  const user = useSession((s) => s.user)!;
  const summary = useSummary();
  const [target, setTarget] = useState("");
  const closed = ["APPROVED", "REJECTED", "COMPLETED"].includes(a.status);
  return (
    <Card className="mb-4 flex flex-wrap items-end gap-3 text-sm">
      <p className="mr-auto self-center">
        Assigned to: <strong>{a.assigned_to ?? "nobody"}</strong>
      </p>
      {!closed && !a.assigned_to_me && (
        <Button disabled={busy} onClick={() => act("assign", { officer_id: user.id })}>
          Assign to me</Button>
      )}
      {!closed && (
        <>
          <Select label="Reassign to" value={target} onChange={(e) => setTarget(e.target.value)}>
            <option value="">Choose officer</option>
            {summary.data?.workload.map((w) => (
              <option key={w.officer_id} value={w.officer_id}>{w.name} ({w.open} open)</option>
            ))}
          </Select>
          <Button variant="outline" disabled={busy || !target}
            onClick={() => act("assign", { officer_id: Number(target) })}>Reassign</Button>
        </>
      )}
      <Select label="Priority" value={a.priority} disabled={busy}
        onChange={(e) => act("priority", { priority: Number(e.target.value) })}>
        {PRIORITY.map((p, i) => <option key={p} value={i}>{p}</option>)}
      </Select>
    </Card>
  );
}

function DecisionForm({ a, act, busy }: { a: ReviewDetail; act: Act; busy: boolean }) {
  const [decision, setDecision] = useState("");
  const [reason, setReason] = useState("");
  const [reviewed, setReviewed] = useState(false);
  if (!a.assigned_to_me) {
    return <Alert tone="info">Assign this application to yourself to record a decision.</Alert>;
  }
  return (
    <Card>
      <h2 className="font-semibold">Record your decision</h2>
      <p className="mb-3 text-sm text-slate-600">
        The decision is yours and is recorded under your name. The citizen sees the reason.
      </p>
      {a.documents.some((d) => !d.accessible) && (
        <div className="mb-3"><Alert tone="info">Consent for a document was withdrawn, so only a
          correction request is possible.</Alert></div>
      )}
      <form className="space-y-3" onSubmit={(e) => {
        e.preventDefault();
        act("decision", { decision, reason, report_id: a.report?.id ?? null,
          documents_reviewed: reviewed });
      }}>
        <fieldset className="flex flex-wrap gap-4 text-sm">
          <legend className="mb-1 font-medium">Decision</legend>
          {Object.entries(DECISIONS).map(([value, text]) => (
            <label key={value} className="flex items-center gap-1">
              <input type="radio" name="decision" value={value} required
                checked={decision === value} onChange={() => setDecision(value)} />
              {text}
            </label>
          ))}
        </fieldset>
        <TextArea label="Reason (at least 10 characters)" required minLength={10} maxLength={1000}
          value={reason} onChange={(e) => setReason(e.target.value)} />
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" className="mt-1" required checked={reviewed}
            onChange={(e) => setReviewed(e.target.checked)} />
          I inspected the verification report and the original documents.
        </label>
        <Button type="submit" disabled={busy}>Record decision</Button>
      </form>
    </Card>
  );
}

function Comments({ a, act, busy }: { a: ReviewDetail; act: Act; busy: boolean }) {
  const [body, setBody] = useState("");
  const [visible, setVisible] = useState(false);
  return (
    <Card className="text-sm">
      <h2 className="text-base font-semibold">Comments</h2>
      <ul className="my-2 space-y-2">
        {a.comments.map((c, i) => (
          <li key={i} className="border-l-4 border-slate-300 pl-3">
            <strong>{c.author}</strong> · {c.is_internal ? "Internal" : "Sent to citizen"} ·{" "}
            {when(c.at)}<br />{c.body}
          </li>
        ))}
      </ul>
      <form className="space-y-2" onSubmit={(e) => {
        e.preventDefault();
        act("comments", { body, is_internal: !visible });
        setBody("");
      }}>
        <TextArea label="Add a comment" required maxLength={2000} value={body}
          onChange={(e) => setBody(e.target.value)} />
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={visible} onChange={(e) => setVisible(e.target.checked)} />
          Send to the citizen (otherwise only officers see it)
        </label>
        <Button type="submit" variant="outline" disabled={busy}>Add comment</Button>
      </form>
    </Card>
  );
}

export function OfficerReview() {
  const { id = "" } = useParams();
  const client = useQueryClient();
  const key = ["officer-application", id];
  const base = `/officer/applications/${Number(id)}`;
  const [preview, setPreview] = useState<ReviewDetail["documents"][number] | null>(null);
  const query = useQuery({
    queryKey: key,
    queryFn: async () => (await api.get<{ application: ReviewDetail }>(base)).data.application,
    refetchOnWindowFocus: false,
  });
  const action = useMutation({
    mutationFn: async ({ path, body }: { path: string; body: object }) =>
      (await api.post<{ application: ReviewDetail }>(`${base}/${path}`, body)).data.application,
    onSuccess: (data) => {
      client.setQueryData(key, data);
      void client.invalidateQueries({ queryKey: ["officer-queue"] });
      void client.invalidateQueries({ queryKey: ["officer-summary"] });
    },
    onError: () => client.invalidateQueries({ queryKey: key }),
  });
  if (query.isPending) return <Loading />;
  if (query.isError && !query.data) return <Alert>{errorMessage(query.error)}</Alert>;
  const a = query.data!;
  const act: Act = (path, body) => action.mutate({ path, body });
  const busy = action.isPending;
  return (
    <>
      <PageTitle title={`${a.service_name} · ${a.reference}`}>
        {statusLabel(a.status)}
        {a.deadline_at && ` · internal target ${new Date(a.deadline_at).toLocaleDateString()}`}
      </PageTitle>
      {action.isError && <div className="mb-3"><Alert>{errorMessage(action.error)}</Alert></div>}
      {a.redacted && (
        <div className="mb-3"><Alert tone="info">Personal data was removed under the retention
          policy. Decisions and status history remain.</Alert></div>
      )}
      <Handling a={a} act={act} busy={busy} />
      {a.report ? (
        <Card>
          <h2 className="font-semibold">Pre-verification report</h2>
          <p className="mt-1 text-sm">
            Completeness: <strong>{a.report.completeness}</strong> · {a.report.recommended_action}
          </p>
          {a.report.missing_documents.length > 0 && (
            <div className="mt-2"><Alert>Missing: {a.report.missing_documents
              .map((c) => CATEGORIES[c]).join(", ")}</Alert></div>
          )}
          <ul className="mt-3 space-y-2">
            {a.report.checks.map((c, i) => (
              <li key={i} className={`border-l-4 pl-3 text-sm ${RESULT[c.status][1]}`}>
                <strong>{c.name}</strong>: {RESULT[c.status][0]}
                <br />{c.reason}
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-slate-600">{a.report.note}</p>
        </Card>
      ) : <Alert tone="info">The automated pre-check has not run yet.</Alert>}
      <div className="mt-4 grid gap-4 md:grid-cols-2">
        <Card className="text-sm">
          <h2 className="text-base font-semibold">Submitted details</h2>
          <dl className="mt-2 space-y-1">
            {a.form_fields.map((f) => (
              <div key={f.name}>
                <dt className="inline font-medium">{f.label}: </dt>
                <dd className="inline">{typeof a.form_data[f.name] === "boolean"
                  ? (a.form_data[f.name] ? "Yes" : "No") : (a.form_data[f.name] ?? "—")}</dd>
              </div>
            ))}
          </dl>
        </Card>
        <Card className="text-sm">
          <h2 className="text-base font-semibold">Original documents</h2>
          <ul className="mt-2 space-y-2">
            {a.documents.map((d) => (
              <li key={d.id} className="flex flex-wrap items-center gap-2">
                <span className="mr-auto break-all">
                  {CATEGORIES[d.category]}: {d.filename}</span>
                {d.accessible && (
                  <Button variant="outline" onClick={() => setPreview(d)}>
                    Open {CATEGORIES[d.category]}</Button>
                )}
              </li>
            ))}
          </ul>
        </Card>
      </div>
      {preview && <Preview key={preview.id} document={preview} onClose={() => setPreview(null)} />}
      <div className="mt-4 space-y-4">
        {a.status === "OFFICER_REVIEW" && (
          <DecisionForm key={a.report?.id} a={a} act={act} busy={busy} />
        )}
        {a.assigned_to_me && ["APPROVED", "REJECTED"].includes(a.status) && (
          <Button disabled={busy} onClick={() => act("complete", {})}>Mark processing complete
          </Button>
        )}
        <div className="grid gap-4 md:grid-cols-2">
          <Card className="text-sm">
            <h2 className="text-base font-semibold">Decision history</h2>
            {a.decisions.length === 0 && <p className="mt-2">No decision yet.</p>}
            <ul className="mt-2 space-y-2">
              {a.decisions.map((d, i) => (
                <li key={i} className="border-l-4 border-navy-700 pl-3">
                  <strong>{statusLabel(d.decision)}</strong> by {d.officer} · {when(d.at)}
                  <br />{d.reason}
                </li>
              ))}
            </ul>
            <h3 className="mt-3 font-semibold">Status changes</h3>
            <ol>{a.history.map((h, i) => (
              <li key={i}>{statusLabel(h.status)} · {when(h.at)}</li>
            ))}</ol>
          </Card>
          <Comments a={a} act={act} busy={busy} />
        </div>
      </div>
    </>
  );
}
