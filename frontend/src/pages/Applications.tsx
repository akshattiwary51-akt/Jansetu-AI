import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import AnswerFields from "../components/AnswerFields";
import { Alert, Button, buttonStyles, Card, Empty, Loading, PageTitle } from "../components/ui";
import { api, errorMessage, toAnswers } from "../lib/api";
import type { ApplicationDetail, ApplicationSummary, FormField } from "../lib/types";
import { useSession } from "../store/session";
import { IN_PROGRESS, statusLabel as label } from "../lib/status";
import { CATEGORIES, useDocuments } from "./Vault";


export function ApplyButton({ slug }: { slug: string }) {
  const user = useSession((s) => s.user);
  const navigate = useNavigate();
  const create = useMutation({
    mutationFn: async () => (await api.post<{ application: ApplicationDetail }>(
      "/applications", { service_slug: slug })).data.application,
    onSuccess: (a) => navigate(`/citizen/applications/${a.id}`),
  });
  if (!user) {
    return <Link to="/login" className={buttonStyles()}>Sign in to apply</Link>;
  }
  if (user.role !== "CITIZEN") return null;
  return (
    <>
      <Button onClick={() => create.mutate()} disabled={create.isPending}>Apply</Button>
      {create.isError && <Alert>{errorMessage(create.error)}</Alert>}
    </>
  );
}

interface Eligibility {
  outcome: string;
  checks: { rule: string; status: string }[];
  note: string;
}

const OUTCOMES: Record<string, string> = {
  conditions_met: "Your answers meet the configured conditions.",
  conditions_not_met: "At least one configured condition is not met.",
  more_information_needed: "Answer all the questions to complete the check.",
  no_rules_configured: "No rules are configured for this service.",
};
const RESULT: Record<string, string> = {
  met: "Met", not_met: "Not met", not_answered: "Not answered", needs_review: "Needs review",
};

export function EligibilityChecker({ slug, fields }: { slug: string; fields: FormField[] }) {
  const asked = fields.filter((f) => f.type === "boolean" || f.type === "number");
  const [values, setValues] = useState<Record<string, string>>({});
  const check = useMutation({
    mutationFn: async () => (await api.post<Eligibility>(
      `/services/${encodeURIComponent(slug)}/eligibility-check`,
      { answers: toAnswers(asked, values) })).data,
  });
  if (!asked.length) return null;
  return (
    <Card className="mt-4 max-w-xl">
      <h2 className="mb-3 font-semibold">Check eligibility (sample rules)</h2>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); check.mutate(); }}>
        <AnswerFields fields={asked} values={values}
          onChange={(name, value) => { check.reset(); setValues({ ...values, [name]: value }); }} />
        <Button type="submit" disabled={check.isPending}>Check</Button>
      </form>
      {check.isError && <Alert>{errorMessage(check.error)}</Alert>}
      {check.data && (
        <div role="status" className="mt-4 space-y-2 text-sm">
          <p className="font-semibold">{OUTCOMES[check.data.outcome]}</p>
          <ul className="list-disc pl-5">
            {check.data.checks.map((c) => <li key={c.rule}>{RESULT[c.status]}: {c.rule}</li>)}
          </ul>
          <p className="text-slate-600">{check.data.note}</p>
        </div>
      )}
    </Card>
  );
}

export function Applications() {
  const query = useQuery({
    queryKey: ["applications"],
    queryFn: async () =>
      (await api.get<{ items: ApplicationSummary[] }>("/applications")).data.items,
  });
  return (
    <>
      <PageTitle title="My applications" />
      {query.isPending && <Loading />}
      {query.isError && <Alert>{errorMessage(query.error)}</Alert>}
      {query.data?.length === 0 && (
        <Empty>No applications yet. <Link to="/services" className="underline">
          Choose a service</Link>.</Empty>
      )}
      <ul className="space-y-2">
        {query.data?.map((a) => (
          <li key={a.id}>
            <Card className="flex flex-wrap items-center gap-3 p-3">
              <Link to={`/citizen/applications/${a.id}`} className="font-semibold underline">
                {a.reference}
              </Link>
              <span className="mr-auto">{a.service_name}</span>
              <span className="text-sm font-semibold">{label(a.status)}</span>
            </Card>
          </li>
        ))}
      </ul>
    </>
  );
}

export function ApplicationPage() {
  const { id = "" } = useParams();
  const query = useQuery({
    queryKey: ["application", id],
    queryFn: async () => (await api.get<{ application: ApplicationDetail }>(
      `/applications/${Number(id)}`)).data.application,
    refetchOnWindowFocus: false,
    refetchInterval: (q) =>
      q.state.data && IN_PROGRESS.includes(q.state.data.status) ? 3000 : false,
  });
  if (query.isPending) return <Loading />;
  if (query.isError) return <Alert>{errorMessage(query.error)}</Alert>;
  const a = query.data;
  return (
    <>
      <PageTitle title={`${a.service_name} · ${a.reference}`}>
        Status: {label(a.status)}
      </PageTitle>
      <FromOfficer application={a} />
      {a.status === "DRAFT" || a.status === "CORRECTION_REQUIRED"
        ? <Draft key={a.id} application={a} /> : <Tracking application={a} />}
    </>
  );
}

function FromOfficer({ application: a }: { application: ApplicationDetail }) {
  if (!a.decisions.length && !a.messages.length) return null;
  const latest = a.decisions.at(-1);
  return (
    <Card className="mb-4 text-sm">
      <h2 className="text-base font-semibold">From the department</h2>
      {latest && (
        <div className="mt-2 border-l-4 border-saffron-500 pl-3">
          <strong>{label(latest.decision)}</strong> · {new Date(latest.at).toLocaleString()}
          <p>{latest.reason}</p>
        </div>
      )}
      {a.messages.map((m, i) => (
        <p key={i} className="mt-2">Message ({new Date(m.at).toLocaleString()}): {m.body}</p>
      ))}
    </Card>
  );
}

function Tracking({ application: a }: { application: ApplicationDetail }) {
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Card>
        <h2 className="font-semibold">Progress</h2>
        <ol className="mt-2 space-y-2 text-sm">
          {a.history.map((h, i) => (
            <li key={i} className="border-l-4 border-leaf-600 pl-3">
              <strong>{label(h.status)}</strong>
              <br />{new Date(h.at).toLocaleString()}
            </li>
          ))}
        </ol>
        {IN_PROGRESS.includes(a.status) && (
          <p role="status" className="mt-3 text-sm">Waiting for the automated pre-check…</p>
        )}
        {a.verification && (
          <p className="mt-3 text-sm">
            Pre-check: {a.verification.completeness}.
            {a.verification.missing_documents.length > 0 && ` Missing: ${
              a.verification.missing_documents.map((c) => CATEGORIES[c]).join(", ")}.`}
          </p>
        )}
      </Card>
      <Card className="text-sm">
        <h2 className="text-base font-semibold">Submitted details</h2>
        <dl className="mt-2 space-y-1">
          {a.form_fields.map((f) => (
            <div key={f.name}>
              <dt className="inline font-medium">{f.label}: </dt>
              <dd className="inline">{String(a.form_data[f.name] ?? "—")
                .replace(/^true$/, "Yes").replace(/^false$/, "No")}</dd>
            </div>
          ))}
        </dl>
        <h3 className="mt-3 font-semibold">Documents</h3>
        <ul className="list-disc pl-5">
          {a.documents.map((d) => <li key={d.id} className="break-all">{d.filename}</li>)}
        </ul>
        <p className="mt-3"><Link to="/citizen/profile" className="underline">
          Manage sharing consent</Link></p>
      </Card>
    </div>
  );
}

function Draft({ application: a }: { application: ApplicationDetail }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const documents = useDocuments();
  const base = `/applications/${a.id}`;
  const [values, setValues] = useState<Record<string, string>>(() =>
    Object.fromEntries(Object.entries(a.form_data).map(([k, v]) => [k, String(v)])));
  const [dirty, setDirty] = useState(false);
  const [consent, setConsent] = useState(false);
  const reload = () => client.invalidateQueries({ queryKey: ["application", String(a.id)] });

  const save = useMutation({
    mutationFn: () => api.patch(base, { form_data: toAnswers(a.form_fields, values) }),
    onSuccess: () => { setDirty(false); return reload(); },
  });
  const toggle = useMutation({
    mutationFn: ({ docId, on }: { docId: number; on: boolean }) => on
      ? api.post(`${base}/documents`, { document_id: docId })
      : api.delete(`${base}/documents/${docId}`),
    onSuccess: () => { setConsent(false); return reload(); },
  });
  const submit = useMutation({
    mutationFn: () => api.post(`${base}/submit`, { consent }),
    onSuccess: () => client.invalidateQueries(),
  });
  const discard = useMutation({
    mutationFn: () => api.delete(base),
    onSuccess: () => {
      client.removeQueries({ queryKey: ["application", String(a.id)] });
      void client.invalidateQueries({ queryKey: ["applications"] });
      navigate("/citizen/applications");
    },
  });
  const correcting = a.status === "CORRECTION_REQUIRED";
  const attached = new Set(a.documents.map((d) => d.id));
  const gaps = [
    ...(a.missing?.fields ?? []),
    ...(a.missing?.documents ?? []).map((c) => CATEGORIES[c]),
    ...(a.missing?.expired ?? []).map((f) => `${f} has expired`),
  ];
  const failure = save.error ?? toggle.error ?? submit.error ?? discard.error;

  return (
    <div className="max-w-2xl space-y-4">
      <Card>
        <h2 className="mb-3 font-semibold">1. Your details</h2>
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
          <AnswerFields fields={a.form_fields} values={values} onChange={(name, value) => {
            setValues({ ...values, [name]: value });
            setDirty(true);
            save.reset();
          }} />
          <Button type="submit" disabled={save.isPending}>Save details</Button>
          {save.isSuccess && <Alert tone="success">Details saved.</Alert>}
        </form>
      </Card>
      <Card>
        <h2 className="font-semibold">2. Documents</h2>
        <p className="mb-3 text-sm text-slate-600">
          Required: {a.required_documents.map((c) => CATEGORIES[c]).join(", ")}.{" "}
          <Link to="/citizen/documents" className="underline">Upload to your vault</Link>
        </p>
        {documents.isPending && <Loading />}
        {documents.isError && <Alert>{errorMessage(documents.error)}</Alert>}
        {documents.data?.length === 0 && <Empty>Your vault is empty.</Empty>}
        {documents.data?.map((d) => (
          <label key={d.id} className="flex gap-2 py-1 text-sm break-all">
            <input type="checkbox" checked={attached.has(d.id)} disabled={toggle.isPending}
              onChange={(e) => toggle.mutate({ docId: d.id, on: e.target.checked })} />
            {d.filename} ({CATEGORIES[d.category]}{d.is_expired ? ", expired" : ""})
          </label>
        ))}
      </Card>
      <Card>
        <h2 className="font-semibold">3. Submit</h2>
        {gaps.length > 0 && (
          <div className="mt-2"><Alert tone="info">Still needed: {gaps.join(", ")}.</Alert></div>
        )}
        {dirty && <p className="mt-2 text-sm">Save your details before submitting.</p>}
        <label className="mt-3 flex gap-2 text-sm">
          <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
          I consent to officers of the receiving department viewing the attached documents for this
          application. I can revoke this later.
        </label>
        <div className="mt-3 flex gap-2">
          <Button onClick={() => submit.mutate()}
            disabled={!consent || dirty || gaps.length > 0 || submit.isPending}>
            {correcting ? "Resubmit application" : "Submit application"}
          </Button>
          {!correcting && (
            <Button variant="outline" disabled={discard.isPending}
              onClick={() => window.confirm("Discard this draft?") && discard.mutate()}>
              Discard draft
            </Button>
          )}
        </div>
      </Card>
      {failure && <Alert>{errorMessage(failure)}</Alert>}
    </div>
  );
}

interface Note { id: number; title: string; body: string; created_at: string; read: boolean }

export function Notifications() {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ["notifications"],
    queryFn: async () =>
      (await api.get<{ unread: number; items: Note[] }>("/notifications")).data,
    refetchInterval: 30000,
  });
  const read = useMutation({
    mutationFn: () => api.post("/notifications/read-all"),
    onSuccess: () => client.invalidateQueries({ queryKey: ["notifications"] }),
  });
  return (
    <>
      <PageTitle title="Notifications">{query.data && `${query.data.unread} unread`}</PageTitle>
      {query.isPending && <Loading />}
      {query.isError && <Alert>{errorMessage(query.error)}</Alert>}
      {read.isError && <Alert>{errorMessage(read.error)}</Alert>}
      {query.data?.items.length === 0 && <Empty>No notifications.</Empty>}
      {!!query.data?.unread && (
        <Button variant="outline" className="mb-3" onClick={() => read.mutate()}>
          Mark all as read
        </Button>
      )}
      <ul className="space-y-2">
        {query.data?.items.map((n) => (
          <li key={n.id}>
            <Card className="p-3">
              <p className={n.read ? "" : "font-semibold"}>{n.title}</p>
              <p className="text-sm text-slate-600">
                {n.body} · {new Date(n.created_at).toLocaleString()}
              </p>
            </Card>
          </li>
        ))}
      </ul>
    </>
  );
}
