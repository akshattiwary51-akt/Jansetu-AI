import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  Alert, Button, Card, Field, Loading, PageTitle, SampleBadge, Select, TextArea,
} from "../components/ui";
import { api, errorMessage } from "../lib/api";
import type { FormField, ServiceDetail } from "../lib/types";
import { CATEGORIES } from "./Vault";

interface Department { id: number; code: string; name: string }
interface Rule { field: string; operator: string; value: boolean | number; message: string }
interface AdminService extends ServiceDetail {
  department_id: number;
  fee_source: string | null;
  processing_target_days: number | null;
  is_active: boolean;
  versions: { version: number; title: string; source: string }[];
  rules: Rule[];
}

const useDepartments = () => useQuery({
  queryKey: ["departments"],
  queryFn: async () => (await api.get<{ items: Department[] }>("/admin/departments")).data.items,
});

export function Departments() {
  const client = useQueryClient();
  const departments = useDepartments();
  const blank = { id: 0, code: "", name: "" };
  const [form, setForm] = useState(blank);
  const save = useMutation({
    mutationFn: () => {
      const body = { code: form.code, name: form.name };
      return form.id ? api.put(`/admin/departments/${form.id}`, body)
        : api.post("/admin/departments", body);
    },
    onSuccess: () => {
      setForm(blank);
      return client.invalidateQueries({ queryKey: ["departments"] });
    },
  });
  return (
    <>
      <PageTitle title="Departments">Officers only see their own department.</PageTitle>
      {departments.isPending && <Loading />}
      {departments.isError && <Alert>{errorMessage(departments.error)}</Alert>}
      <ul className="mb-4 max-w-xl space-y-2">
        {departments.data?.map((d) => (
          <li key={d.id}>
            <Card className="flex items-center gap-3 p-3 text-sm">
              <strong>{d.code}</strong><span className="mr-auto">{d.name}</span>
              <Button variant="outline" onClick={() => setForm(d)}>Rename {d.code}</Button>
            </Card>
          </li>
        ))}
      </ul>
      <Card className="max-w-xl">
        <h2 className="mb-2 font-semibold">{form.id ? `Rename ${form.code}` : "New department"}</h2>
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
          <Field label="Code (capital letters and digits)" required pattern="[A-Z0-9]{2,20}"
            value={form.code} disabled={!!form.id}
            onChange={(e) => setForm({ ...form, code: e.target.value.toUpperCase() })} />
          <Field label="Name" required minLength={2} value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })} />
          <Button type="submit" disabled={save.isPending}>Save department</Button>
          {form.id > 0 && <Button type="button" variant="outline" className="ml-2"
            onClick={() => setForm(blank)}>Cancel</Button>}
          {save.isError && <Alert>{errorMessage(save.error)}</Alert>}
        </form>
      </Card>
    </>
  );
}

// ---- rules ----

interface RuleDraft { field: string; operator: string; value: string; message: string }
const toDraft = (r: Rule): RuleDraft => ({ ...r, value: String(r.value) });
const fromDraft = (fields: FormField[]) => (r: RuleDraft) => ({
  ...r,
  value: fields.find((f) => f.name === r.field)?.type === "boolean"
    ? r.value === "true" : Number(r.value),
});

function RuleRows({ fields, rules, onChange }:
  { fields: FormField[]; rules: RuleDraft[]; onChange: (rules: RuleDraft[]) => void }) {
  const usable = fields.filter((f) => f.name && (f.type === "number" || f.type === "boolean"));
  const set = (i: number, change: Partial<RuleDraft>) =>
    onChange(rules.map((r, n) => (n === i ? { ...r, ...change } : r)));
  return (
    <div className="space-y-3">
      {rules.map((r, i) => {
        const boolean = usable.find((f) => f.name === r.field)?.type === "boolean";
        return (
          <fieldset key={i} className="grid gap-2 rounded border border-slate-200 p-3 sm:grid-cols-3">
            <legend className="px-1 text-sm font-medium">Rule {i + 1}</legend>
            <Select label="Form field" required value={r.field} onChange={(e) => {
              const isBool = usable.find((f) => f.name === e.target.value)?.type === "boolean";
              set(i, { field: e.target.value, operator: "eq", value: isBool ? "true" : "" });
            }}>
              <option value="">Choose</option>
              {usable.map((f) => <option key={f.name} value={f.name}>{f.label || f.name}</option>)}
            </Select>
            <Select label="Condition" value={r.operator}
              onChange={(e) => set(i, { operator: e.target.value })}>
              <option value="eq">equals</option>
              {!boolean && <option value="gte">at least</option>}
              {!boolean && <option value="lte">at most</option>}
            </Select>
            {boolean ? (
              <Select label="Value" value={r.value} onChange={(e) => set(i, { value: e.target.value })}>
                <option value="true">Yes</option><option value="false">No</option>
              </Select>
            ) : (
              <Field label="Value" type="number" step="any" required value={r.value}
                onChange={(e) => set(i, { value: e.target.value })} />
            )}
            <div className="sm:col-span-3">
              <Field label="Condition shown to citizens" required minLength={5} value={r.message}
                onChange={(e) => set(i, { message: e.target.value })} />
            </div>
            <Button type="button" variant="outline"
              onClick={() => onChange(rules.filter((_, n) => n !== i))}>Remove rule {i + 1}</Button>
          </fieldset>
        );
      })}
      <Button type="button" variant="outline" onClick={() =>
        onChange([...rules, { field: "", operator: "eq", value: "", message: "" }])}>
        Add rule</Button>
    </div>
  );
}

function PolicyForm({ service, onDone }: { service: AdminService; onDone: () => void }) {
  const [title, setTitle] = useState(service.versions.at(-1)?.title ?? "");
  const [source, setSource] = useState("");
  const [rules, setRules] = useState(service.rules.map(toDraft));
  const publish = useMutation({
    mutationFn: () => api.post(`/admin/services/${service.slug}/policies`,
      { title, source, rules: rules.map(fromDraft(service.form_fields)) }),
    onSuccess: onDone,
  });
  return (
    <Card>
      <h2 className="font-semibold">Publish new rule version</h2>
      <p className="mb-3 text-sm text-slate-600">
        Earlier versions are kept. Submitted applications keep their version; unsent drafts move to the new one.
      </p>
      <ul className="mb-3 list-disc pl-5 text-sm">
        {service.versions.map((v) => (
          <li key={v.version}>Version {v.version}: {v.title} (source: {v.source})</li>
        ))}
      </ul>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); publish.mutate(); }}>
        <Field label="Policy title" required minLength={4} value={title}
          onChange={(e) => setTitle(e.target.value)} />
        <Field label="Official source (order, notification, or SAMPLE)" required minLength={4}
          value={source} onChange={(e) => setSource(e.target.value)} />
        <RuleRows fields={service.form_fields} rules={rules} onChange={setRules} />
        <Button type="submit" disabled={publish.isPending}>Publish version</Button>
        {publish.isError && <Alert>{errorMessage(publish.error)}</Alert>}
        {publish.isSuccess && <Alert tone="success">New version published.</Alert>}
      </form>
    </Card>
  );
}

// ---- service details ----

const BLANK = {
  slug: "", department_id: "", name: "", description: "", jurisdiction: "", instructions: "",
  stages: "Submitted\nAutomated pre-check\nOfficer review\nDecision",
  documents: [] as string[], fee_amount: "", fee_source: "", target: "",
  is_active: true, is_sample: true,
  fields: [{ name: "", label: "", type: "text", required: true }] as FormField[],
  policy_title: "", policy_source: "",
};

function initial(s: AdminService | null): typeof BLANK {
  if (!s) return BLANK;
  return {
    ...BLANK, slug: s.slug, department_id: String(s.department_id), name: s.name,
    description: s.description, jurisdiction: s.jurisdiction, instructions: s.instructions,
    stages: s.processing_stages.join("\n"), documents: s.required_documents,
    fee_amount: s.fee_amount ?? "", fee_source: s.fee_source ?? "",
    target: s.processing_target_days ? String(s.processing_target_days) : "",
    is_active: s.is_active, is_sample: s.is_sample, fields: s.form_fields,
  };
}

function ServiceForm({ service, onDone }:
  { service: AdminService | null; onDone: () => void }) {
  const departments = useDepartments();
  const [form, setForm] = useState(() => initial(service));
  const [rules, setRules] = useState<RuleDraft[]>([]);
  const set = (change: Partial<typeof BLANK>) => setForm({ ...form, ...change });
  const setField = (i: number, change: Partial<FormField>) =>
    set({ fields: form.fields.map((f, n) => (n === i ? { ...f, ...change } : f)) });
  const save = useMutation({
    mutationFn: () => {
      const body = {
        name: form.name, description: form.description, jurisdiction: form.jurisdiction,
        instructions: form.instructions,
        processing_stages: form.stages.split("\n").map((s) => s.trim()).filter(Boolean),
        required_documents: form.documents, form_fields: form.fields,
        fee_amount: form.fee_amount || null, fee_source: form.fee_source || null,
        processing_target_days: form.target ? Number(form.target) : null,
        is_active: form.is_active, is_sample: form.is_sample,
      };
      if (service) return api.patch<unknown>(`/admin/services/${service.slug}`, body);
      return api.post<unknown>("/admin/services", {
        ...body, slug: form.slug, department_id: Number(form.department_id),
        policy: { title: form.policy_title, source: form.policy_source,
          rules: rules.map(fromDraft(form.fields)) },
      });
    },
    onSuccess: onDone,
  });
  return (
    <Card>
      <h2 className="mb-3 font-semibold">{service ? "Service details" : "New service"}</h2>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        {!service && (
          <>
            <Field label="Identifier (lowercase and hyphens)" required pattern="[a-z0-9\-]{3,80}"
              value={form.slug} onChange={(e) => set({ slug: e.target.value })} />
            <Select label="Department" required value={form.department_id}
              onChange={(e) => set({ department_id: e.target.value })}>
              <option value="">Choose</option>
              {departments.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </Select>
          </>
        )}
        <Field label="Service name" required minLength={3} value={form.name}
          onChange={(e) => set({ name: e.target.value })} />
        <TextArea label="Description" required value={form.description}
          onChange={(e) => set({ description: e.target.value })} />
        <Field label="Jurisdiction" required minLength={2} value={form.jurisdiction}
          onChange={(e) => set({ jurisdiction: e.target.value })} />
        <TextArea label="Instructions for citizens" required value={form.instructions}
          onChange={(e) => set({ instructions: e.target.value })} />
        <TextArea label="Processing stages (one per line)" required value={form.stages}
          onChange={(e) => set({ stages: e.target.value })} />
        <fieldset className="flex flex-wrap gap-3 text-sm">
          <legend className="font-medium">Required documents</legend>
          {Object.entries(CATEGORIES).map(([key, text]) => (
            <label key={key} className="flex items-center gap-1">
              <input type="checkbox" checked={form.documents.includes(key)} onChange={(e) =>
                set({ documents: e.target.checked ? [...form.documents, key]
                  : form.documents.filter((d) => d !== key) })} />
              {text}
            </label>
          ))}
        </fieldset>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Fee (blank if undocumented)" type="number" min="0" step="0.01"
            value={form.fee_amount} onChange={(e) => set({ fee_amount: e.target.value })} />
          <Field label="Fee source" value={form.fee_source}
            required={!!form.fee_amount}
            onChange={(e) => set({ fee_source: e.target.value })} />
          <Field label="Internal target (days)" type="number" min="1" max="365"
            value={form.target} onChange={(e) => set({ target: e.target.value })} />
        </div>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">Application form fields</legend>
          {form.fields.map((f, i) => (
            <div key={i} className="grid items-end gap-2 sm:grid-cols-5">
              <Field label={`Field ${i + 1} key`} required pattern="[a-z][a-z0-9_]{1,40}"
                value={f.name} onChange={(e) => setField(i, { name: e.target.value })} />
              <Field label={`Field ${i + 1} label`} required minLength={2} value={f.label}
                onChange={(e) => setField(i, { label: e.target.value })} />
              <Select label={`Field ${i + 1} type`} value={f.type}
                onChange={(e) => setField(i, { type: e.target.value as FormField["type"] })}>
                <option value="text">Text</option><option value="number">Number</option>
                <option value="date">Date</option><option value="boolean">Yes / No</option>
              </Select>
              <label className="flex items-center gap-1 pb-2 text-sm">
                <input type="checkbox" checked={f.required}
                  onChange={(e) => setField(i, { required: e.target.checked })} />
                Required
              </label>
              <Button type="button" variant="outline" disabled={form.fields.length === 1}
                onClick={() => set({ fields: form.fields.filter((_, n) => n !== i) })}>
                Remove field {i + 1}</Button>
            </div>
          ))}
          <Button type="button" variant="outline" onClick={() => set({ fields: [...form.fields,
            { name: "", label: "", type: "text", required: true }] })}>Add field</Button>
        </fieldset>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={form.is_active}
            onChange={(e) => set({ is_active: e.target.checked })} />
          Open to citizens
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={form.is_sample}
            onChange={(e) => set({ is_sample: e.target.checked })} />
          Label as sample data (not an actual government requirement)
        </label>
        {!service && (
          <>
            <Field label="Policy title" required minLength={4} value={form.policy_title}
              onChange={(e) => set({ policy_title: e.target.value })} />
            <Field label="Official source (order, notification, or SAMPLE)" required minLength={4}
              value={form.policy_source} onChange={(e) => set({ policy_source: e.target.value })} />
            <RuleRows fields={form.fields} rules={rules} onChange={setRules} />
          </>
        )}
        <Button type="submit" disabled={save.isPending}>
          {service ? "Save changes" : "Create service"}</Button>
        {save.isError && <Alert>{errorMessage(save.error)}</Alert>}
        {save.isSuccess && <Alert tone="success">Saved.</Alert>}
      </form>
    </Card>
  );
}

export function Services() {
  const client = useQueryClient();
  const [selected, setSelected] = useState<string | null>(null); // slug, or "" for new
  const query = useQuery({
    queryKey: ["admin-services"],
    queryFn: async () => (await api.get<{ items: AdminService[] }>("/admin/services")).data.items,
  });
  const reload = () => client.invalidateQueries({ queryKey: ["admin-services"] });
  const service = query.data?.find((s) => s.slug === selected) ?? null;
  return (
    <>
      <PageTitle title="Services and rules">
        Eligibility is decided only by these rules, never by a language model.
      </PageTitle>
      {query.isPending && <Loading />}
      {query.isError && <Alert>{errorMessage(query.error)}</Alert>}
      <ul className="mb-4 space-y-2">
        {query.data?.map((s) => (
          <li key={s.slug}>
            <Card className="flex flex-wrap items-center gap-3 p-3 text-sm">
              <span className="mr-auto font-semibold">{s.name}</span>
              {s.is_sample && <SampleBadge />}
              <span>{s.is_active ? "Open" : "Closed"} · rules v{s.versions.at(-1)?.version ?? "—"}</span>
              <Button variant="outline" onClick={() => setSelected(s.slug)}>Edit {s.name}</Button>
            </Card>
          </li>
        ))}
      </ul>
      <Button className="mb-4" onClick={() => setSelected("")}>New service</Button>
      {selected === "" && <ServiceForm key="new" service={null}
        onDone={() => { setSelected(null); void reload(); }} />}
      {service && (
        <div className="space-y-4">
          <ServiceForm key={service.slug} service={service} onDone={() => void reload()} />
          <PolicyForm key={`${service.slug}-rules`} service={service}
            onDone={() => void reload()} />
        </div>
      )}
    </>
  );
}
