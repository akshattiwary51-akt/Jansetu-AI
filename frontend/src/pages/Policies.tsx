import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { Alert, Button, Card, Empty, Field, Loading, PageTitle, SampleBadge }
  from "../components/ui";
import { api, errorMessage } from "../lib/api";
import type { Page, ServiceSummary } from "../lib/types";

interface Policy {
  id: number; title: string; version: number; pages: number; chunks: number; flagged: number;
  is_active: boolean; is_sample: boolean; in_use: boolean;
}

const select = "mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2";

export default function Policies() {
  const client = useQueryClient();
  const [title, setTitle] = useState("");
  const [department, setDepartment] = useState("");
  const [service, setService] = useState("");
  const file = useRef<HTMLInputElement>(null);
  const refresh = () => client.invalidateQueries({ queryKey: ["policies"] });
  const list = useQuery({
    queryKey: ["policies"],
    queryFn: async () =>
      (await api.get<{ items: Policy[] }>("/admin/knowledge-documents")).data.items,
  });
  const departments = useQuery({
    queryKey: ["departments"],
    queryFn: async () => (await api.get<Page<{ id: number; name: string; code: string }>>(
      "/admin/departments", { params: { page_size: 100 } })).data.items,
  });
  const code = departments.data?.find((d) => d.id === Number(department))?.code;
  const services = useQuery({
    queryKey: ["services", "department", code],
    enabled: !!code,
    queryFn: async () => (await api.get<Page<ServiceSummary>>(
      "/services", { params: { department: code, page_size: 100 } })).data.items,
  });
  const upload = useMutation({
    mutationFn: () => {
      const form = new FormData();
      const chosen = file.current?.files?.[0];
      if (chosen) form.append("file", chosen);
      form.append("title", title);
      form.append("department_id", department);
      form.append("service_slug", service);
      return api.post("/admin/knowledge-documents", form, { timeout: 120000 });
    },
    onSuccess: () => {
      if (file.current) file.current.value = "";
      return refresh();
    },
  });
  const toggle = useMutation({
    mutationFn: (p: Policy) =>
      api.patch(`/admin/knowledge-documents/${p.id}`, { is_active: !p.is_active }),
    onSuccess: refresh,
  });
  return (
    <>
      <PageTitle title="Policy documents">
        Text PDFs only. Uploading the same title adds a new version; earlier ones are kept.
      </PageTitle>
      <Card className="mb-6">
        <form className="grid gap-3 sm:grid-cols-2"
          onSubmit={(e) => { e.preventDefault(); upload.mutate(); }}>
          <Field label="Title" required minLength={4} value={title}
            onChange={(e) => setTitle(e.target.value)} />
          <label className="text-sm font-medium">PDF file
            <input ref={file} type="file" required accept="application/pdf"
              className="mt-1 block w-full text-sm" />
          </label>
          <label className="text-sm font-medium">Department
            <select required className={select} value={department}
              onChange={(e) => { setDepartment(e.target.value); setService(""); }}>
              <option value="">Select…</option>
              {departments.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
          </label>
          <label className="text-sm font-medium">Service (optional)
            <select className={select} value={service}
              onChange={(e) => setService(e.target.value)}>
              <option value="">Whole department</option>
              {services.data?.map((s) => <option key={s.slug} value={s.slug}>{s.name}</option>)}
            </select>
          </label>
          <div><Button type="submit" disabled={upload.isPending}>
            {upload.isPending ? "Indexing…" : "Upload and index"}</Button></div>
        </form>
        <div className="mt-3 space-y-2">
          {upload.isError && <Alert>{errorMessage(upload.error)}</Alert>}
          {upload.isSuccess && <Alert tone="success">Document indexed.</Alert>}
          {toggle.isError && <Alert>{errorMessage(toggle.error)}</Alert>}
        </div>
      </Card>
      {list.isPending && <Loading />}
      {list.isError && <Alert>{errorMessage(list.error)}</Alert>}
      {list.data?.length === 0 && <Empty>No policy documents.</Empty>}
      <ul className="space-y-2">
        {list.data?.map((p) => (
          <li key={p.id}>
            <Card className="flex flex-wrap items-center gap-3 p-3">
              <div className="mr-auto">
                <p className="font-medium">{p.title} · v{p.version}{" "}
                  {p.is_sample && <SampleBadge />}</p>
                <p className="text-sm text-slate-600">
                  {p.in_use ? "In use" : p.is_active ? "Superseded" : "Withdrawn"} · {p.pages}{" "}
                  pages · {p.chunks} passages
                  {p.flagged > 0 && ` · ${p.flagged} excluded as possible injected instructions`}
                </p>
              </div>
              <Button variant="outline" disabled={toggle.isPending}
                onClick={() => toggle.mutate(p)}>
                {p.is_active ? "Withdraw" : "Restore"}
              </Button>
            </Card>
          </li>
        ))}
      </ul>
    </>
  );
}
