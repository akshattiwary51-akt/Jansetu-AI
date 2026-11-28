import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Alert, Button, Card, Field, Loading } from "../components/ui";
import { api, errorMessage } from "../lib/api";
import type { Extraction, Fields, VaultDocument } from "../lib/types";

const LABELS: [keyof Fields, string, string][] = [
  ["name", "Name", "text"], ["date_of_birth", "Date of birth", "date"],
  ["address", "Address", "text"], ["annual_income", "Annual income (digits)", "text"],
  ["document_number", "Document number (last four only)", "text"],
];

type Detail = VaultDocument & { extraction: Extraction | null };

function ConfirmForm({ document }: { document: Detail & { extraction: Extraction } }) {
  const client = useQueryClient();
  const { ocr, confirmed, text, truncated } = document.extraction;
  const [values, setValues] = useState<Fields>(confirmed ?? ocr);
  const save = useMutation({
    mutationFn: () => api.post(`/documents/${document.id}/confirm`, {
      fields: Object.fromEntries(Object.entries(values).filter(([, v]) => v)),
    }),
    onSuccess: () => client.invalidateQueries(),
  });
  return (
    <>
      <Alert tone="info">
        Reading can be wrong. Check each value against your document. Confirming records your
        statement; it does not verify the document.
        {truncated && " Only the first pages were read."}
      </Alert>
      <form className="mt-3 space-y-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        {LABELS.map(([key, label, type]) => (
          <Field key={key} label={label} type={type} value={values[key] ?? ""}
            readOnly={key === "document_number"}
            onChange={(e) => { save.reset(); setValues({ ...values, [key]: e.target.value }); }} />
        ))}
        <Button type="submit" disabled={save.isPending}>Confirm these details</Button>
        {save.isSuccess && <Alert tone="success">Details confirmed.</Alert>}
        {save.isError && <Alert>{errorMessage(save.error)}</Alert>}
      </form>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer">Text that was read</summary>
        <pre className="mt-2 max-h-60 overflow-auto whitespace-pre-wrap">{text}</pre>
      </details>
    </>
  );
}

export default function ExtractionPanel({ id, onClose }: { id: number; onClose: () => void }) {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ["extraction", id],
    queryFn: async () =>
      (await api.get<{ document: Detail }>(`/documents/${id}/extraction`)).data.document,
    refetchOnWindowFocus: false,
  });
  const read = useMutation({
    mutationFn: () => api.post(`/documents/${id}/extract`, null, { timeout: 120000 }),
    onSuccess: () => client.invalidateQueries(),
  });
  const document = query.data;
  return (
    <Card className="mt-4 max-w-xl">
      <div className="mb-3 flex justify-between gap-3">
        <h2 className="font-semibold break-all">Details in {document?.filename}</h2>
        <Button variant="outline" onClick={onClose}>Close</Button>
      </div>
      {query.isPending && <Loading />}
      {query.isError && <Alert>{errorMessage(query.error)}</Alert>}
      {document && (
        <>
          <Button variant="outline" className="mb-3" disabled={read.isPending}
            onClick={() => read.mutate()}>
            {read.isPending ? "Reading…" : document.extraction ? "Read again" : "Read document"}
          </Button>
          {read.isError && <Alert>{errorMessage(read.error)}</Alert>}
          {document.extraction && (
            <ConfirmForm key={`${read.submittedAt}-${document.extraction.engine}`}
              document={{ ...document, extraction: document.extraction }} />
          )}
        </>
      )}
    </Card>
  );
}
