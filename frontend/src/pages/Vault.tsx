import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Alert, Button, Card, Empty, Field, Loading, PageTitle } from "../components/ui";
import { api, errorMessage } from "../lib/api";
import type { Consent, VaultDocument } from "../lib/types";
import ExtractionPanel from "./Extraction";

export const CATEGORIES: Record<string, string> = {
  identity: "Identity proof", address: "Address proof", income: "Income proof",
  birth: "Birth proof", education: "Educational certificate", supporting: "Supporting document",
};

const STATUS: Record<string, string> = {
  UPLOADED: "Uploaded, not verified",
  EXTRACTED: "Read, waiting for your check (not verified)",
  CITIZEN_CONFIRMED: "Confirmed by you (not verified)",
};

export const useDocuments = () => useQuery({
  queryKey: ["documents"],
  queryFn: async () => (await api.get<{ items: VaultDocument[] }>("/documents")).data.items,
});

/** Files need the Authorization header, so they are fetched and shown from a local blob URL. */
export function Preview({ document, onClose }: {
  document: Pick<VaultDocument, "id" | "filename" | "mime_type">;
  onClose: () => void;
}) {
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    let created = "";
    let cancelled = false;
    api.get<Blob>(`/documents/${document.id}/content`, { responseType: "blob" })
      .then(({ data }) => {
        if (cancelled) return;
        created = URL.createObjectURL(new Blob([data], { type: document.mime_type }));
        setUrl(created);
      })
      .catch(() => !cancelled && setError("Could not open this document."));
    return () => {
      cancelled = true;
      if (created) URL.revokeObjectURL(created);
    };
  }, [document]);
  return (
    <Card className="mt-4">
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 className="font-semibold break-all">{document.filename}</h2>
        <div className="flex gap-2">
          {url && <a className="self-center text-sm underline" href={url}
            download={document.filename}>Download</a>}
          <Button variant="outline" onClick={onClose}>Close preview</Button>
        </div>
      </div>
      {error && <Alert>{error}</Alert>}
      {!url && !error && <Loading />}
      {url && (document.mime_type === "application/pdf"
        ? <iframe title={`Preview of ${document.filename}`} src={url} className="h-[70vh] w-full" />
        : <img src={url} alt={`Preview of ${document.filename}`} className="max-h-[70vh]" />)}
    </Card>
  );
}

export function Documents() {
  const client = useQueryClient();
  const documents = useDocuments();
  const [category, setCategory] = useState("identity");
  const [expires, setExpires] = useState("");
  const [preview, setPreview] = useState<VaultDocument | null>(null);
  const [reading, setReading] = useState<number | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const refresh = () => client.invalidateQueries();

  const upload = useMutation({
    mutationFn: async () => {
      const file = fileInput.current?.files?.[0];
      if (!file) throw new Error("no file");
      const form = new FormData();
      form.append("file", file);
      form.append("category", category);
      form.append("expires_on", expires);
      await api.post("/documents", form, { timeout: 60000 });
    },
    onSuccess: () => {
      if (fileInput.current) fileInput.current.value = "";
      setExpires("");
      void refresh();
    },
  });
  const remove = useMutation({
    mutationFn: (id: number) => api.delete(`/documents/${id}`),
    onSuccess: (_r, id) => {
      if (preview?.id === id) setPreview(null);
      if (reading === id) setReading(null);
      void refresh();
    },
  });

  return (
    <>
      <PageTitle title="Document vault">
        PDF, PNG or JPEG up to 10 MB. Uploading a document does not verify it. Use synthetic
        documents only.
      </PageTitle>
      <Card className="mb-6">
        <form className="grid gap-3 sm:grid-cols-4 sm:items-end"
          onSubmit={(e) => { e.preventDefault(); upload.mutate(); }}>
          <label className="text-sm font-medium">File
            <input ref={fileInput} type="file" required className="mt-1 block w-full text-sm"
              accept="application/pdf,image/png,image/jpeg" />
          </label>
          <label className="text-sm font-medium">Category
            <select className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2"
              value={category} onChange={(e) => setCategory(e.target.value)}>
              {Object.entries(CATEGORIES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <Field label="Expiry date (optional)" type="date" value={expires}
            onChange={(e) => setExpires(e.target.value)} />
          <Button type="submit" disabled={upload.isPending}>
            {upload.isPending ? "Uploading…" : "Upload"}
          </Button>
        </form>
        <div className="mt-3 space-y-2">
          {upload.isError && <Alert>{errorMessage(upload.error)}</Alert>}
          {upload.isSuccess && <Alert tone="success">Document uploaded.</Alert>}
          {remove.isError && <Alert>{errorMessage(remove.error)}</Alert>}
        </div>
      </Card>
      {documents.isPending && <Loading />}
      {documents.isError && <Alert>{errorMessage(documents.error)}</Alert>}
      {documents.data?.length === 0 && <Empty>Your vault is empty.</Empty>}
      <ul className="space-y-2">
        {documents.data?.map((d) => (
          <li key={d.id}>
            <Card className="flex flex-wrap items-center gap-3 p-3">
              <div className="mr-auto">
                <p className="font-medium break-all">{d.filename}</p>
                <p className="text-sm text-slate-600">
                  {CATEGORIES[d.category]} · {Math.ceil(d.size_bytes / 1024)} KB ·{" "}
                  {STATUS[d.status] ?? d.status}
                  {d.expires_on && ` · ${d.is_expired ? "Expired" : "Expires"} ${d.expires_on}`}
                </p>
              </div>
              <Button variant="outline" onClick={() => setPreview(d)}>Preview</Button>
              <Button variant="outline" onClick={() => setReading(d.id)}>Read details</Button>
              <Button variant="outline" disabled={remove.isPending}
                onClick={() => window.confirm(`Delete ${d.filename}?`) && remove.mutate(d.id)}>
                Delete
              </Button>
            </Card>
          </li>
        ))}
      </ul>
      {reading && (
        <ExtractionPanel key={reading} id={reading} onClose={() => setReading(null)} />
      )}
      {preview && <Preview key={preview.id} document={preview} onClose={() => setPreview(null)} />}
    </>
  );
}

export function Consents() {
  const client = useQueryClient();
  const consents = useQuery({
    queryKey: ["consents"],
    queryFn: async () => (await api.get<{ items: Consent[] }>("/consents")).data.items,
  });
  const change = useMutation({
    mutationFn: (c: Consent) =>
      api.post(`/consents/${c.id}/${c.revoked_at ? "grant" : "revoke"}`),
    onSuccess: () => client.invalidateQueries({ queryKey: ["consents"] }),
  });
  return (
    <section className="mt-8">
      <h2 className="text-lg font-semibold">Document sharing consent</h2>
      <p className="mb-3 text-sm text-slate-600">
        Active consent lets officers of the receiving department open that document.
      </p>
      {consents.isPending && <Loading />}
      {consents.isError && <Alert>{errorMessage(consents.error)}</Alert>}
      {change.isError && <Alert>{errorMessage(change.error)}</Alert>}
      {consents.data?.length === 0 && <Empty>You have not shared any documents.</Empty>}
      <ul className="space-y-2">
        {consents.data?.map((c) => (
          <li key={c.id}>
            <Card className="flex flex-wrap items-center gap-3 p-3">
              <p className="mr-auto text-sm break-all">
                <strong>{c.filename}</strong> for {c.reference} ·{" "}
                {c.revoked_at ? "Revoked" : "Active"}
              </p>
              <Button variant="outline" disabled={change.isPending}
                onClick={() => change.mutate(c)}>
                {c.revoked_at ? "Grant again" : "Revoke"}
              </Button>
            </Card>
          </li>
        ))}
      </ul>
    </section>
  );
}
