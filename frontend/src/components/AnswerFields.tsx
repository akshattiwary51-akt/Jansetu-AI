import type { FormField } from "../lib/types";
import { Field } from "./ui";

export default function AnswerFields({ fields, values, onChange }: {
  fields: FormField[];
  values: Record<string, string>;
  onChange: (name: string, value: string) => void;
}) {
  return (
    <>
      {fields.map((f) => f.type === "boolean" ? (
        <label key={f.name} className="block text-sm font-medium">{f.label}
          <select className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2"
            value={values[f.name] ?? ""} onChange={(e) => onChange(f.name, e.target.value)}>
            <option value="">Select…</option>
            <option value="true">Yes</option>
            <option value="false">No</option>
          </select>
        </label>
      ) : (
        <Field key={f.name} label={f.label} type={f.type} min={f.type === "number" ? 0 : undefined}
          value={values[f.name] ?? ""} onChange={(e) => onChange(f.name, e.target.value)} />
      ))}
    </>
  );
}
