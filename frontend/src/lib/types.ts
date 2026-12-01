export type Role = "CITIZEN" | "OFFICER" | "ADMIN";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  profile?: {
    phone: string | null;
    address: string | null;
    date_of_birth: string | null;
    preferred_language: string;
  };
  officer?: { employee_code: string; department_id: number; department: string };
}

export interface ServiceSummary {
  slug: string;
  name: string;
  description: string;
  department: string;
  department_code: string;
  jurisdiction: string;
  is_sample: boolean;
}

export interface ServiceDetail extends ServiceSummary {
  eligibility: string[];
  required_documents: string[];
  instructions: string;
  processing_stages: string[];
  fee_amount: string | null;
  fee_source: string | null;
  form_fields: FormField[];
  policy: { title: string; source: string; version: number } | null;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
}

export interface FormField {
  name: string;
  label: string;
  type: "text" | "number" | "date" | "boolean";
  required: boolean;
}

export interface VaultDocument {
  id: number;
  category: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  status: string;
  expires_on: string | null;
  is_expired: boolean;
}

export interface ApplicationSummary {
  id: number;
  reference: string;
  status: string;
  service_name: string;
  submitted_at: string | null;
}

export type Answers = Record<string, string | number | boolean | null>;

export interface ApplicationDetail extends ApplicationSummary {
  form_data: Answers;
  form_fields: FormField[];
  required_documents: string[];
  documents: VaultDocument[];
  missing: { fields: string[]; documents: string[]; expired: string[] } | null;
  history: { status: string; at: string }[];
  decisions: { decision: string; reason: string; at: string }[];
  messages: { body: string; at: string }[];
  verification: {
    completeness: string;
    missing_documents: string[];
    checked_at: string;
  } | null;
}

export interface Consent {
  id: number;
  filename: string;
  reference: string;
  application_id: number;
  revoked_at: string | null;
}

export type Fields = Partial<Record<
  "name" | "date_of_birth" | "address" | "annual_income" | "document_number", string>>;

export interface Extraction {
  ocr: Fields;
  confirmed: Fields | null;
  suggested_category: string | null;
  engine: string;
  truncated: boolean;
  text?: string;
}

export interface AssistantReply {
  reply: string;
  confidence: "high" | "medium" | "low" | "none" | null;
  mode: "rules" | "quote" | "model";
  context: Record<string, unknown>;
  suggestions: string[];
  service: { slug: string; name: string } | null;
  sources: {
    document: string; version: number; section: string | null; page: number | null;
    sample: boolean; excerpt: string | null;
  }[];
}

export interface QueueItem {
  id: number;
  reference: string;
  service_name: string;
  status: string;
  priority: number;
  submitted_at: string | null;
  deadline_at: string | null;
  escalated: boolean;
  assigned_to_me: boolean;
  assigned_to: string | null;
  service_slug: string;
  redacted: boolean;
  missing_documents: string[];
  completeness: string | null;
}

export interface Report {
  completeness: string;
  checks: { name: string; status: "passed" | "failed" | "review_required"; reason: string }[];
  missing_documents: string[];
  recommended_action: string;
  generated_at: string;
  note: string;
}

export interface ReviewDetail extends QueueItem {
  form_data: Answers;
  form_fields: FormField[];
  documents: (Pick<VaultDocument, "id" | "category" | "filename" | "mime_type" | "status"> &
    { accessible: boolean })[];
  report: (Report & { id: number }) | null;
  comments: { author: string; body: string; is_internal: boolean; at: string }[];
  decisions: { officer: string; decision: string; reason: string; at: string }[];
  history: { status: string; at: string }[];
}

export interface Workload {
  officer_id: number;
  name: string;
  department: string;
  open: number;
}
