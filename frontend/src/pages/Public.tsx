import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Alert, buttonStyles, Button, Card, cn, Empty, Field, Loading, PageTitle, SampleBadge }
  from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { ApplyButton, EligibilityChecker } from "./Applications";
import type { Page, ServiceDetail, ServiceSummary } from "../lib/types";

export function Landing() {
  return (
    <>
      <section className="rounded-xl bg-navy-900 px-6 py-12 text-white sm:px-10">
        <h1 className="max-w-2xl text-3xl font-bold sm:text-4xl">
          Verify Once. Apply Anywhere. Process Intelligently.
        </h1>
        <p className="mt-4 max-w-2xl text-slate-200">
          A prototype platform for finding government services, applying with reusable documents
          and tracking your applications.
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link to="/services" className={cn(buttonStyles({ variant: "accent" }))}>
            Browse services
          </Link>
          <Link to="/register" className={cn(buttonStyles({ variant: "outline" }), "text-navy-900")}>
            Create citizen account
          </Link>
        </div>
      </section>
      <div className="mt-6 grid gap-4 sm:grid-cols-3">
        {[
          ["Verify once", "Reuse documents across applications, only with your consent.", "Document vault available"],
          ["Apply anywhere", "One catalogue of services across departments.", "Catalogue available"],
          ["Process intelligently", "Checks assist officers. People make every decision.", "Pre-checks and officer review available"],
        ].map(([title, text, state]) => (
          <Card key={title}>
            <h2 className="font-semibold">{title}</h2>
            <p className="mt-1 text-sm text-slate-600">{text}</p>
            <p className="mt-3 text-xs font-semibold text-leaf-600">{state}</p>
          </Card>
        ))}
      </div>
    </>
  );
}

export function About() {
  return (
    <>
      <PageTitle title="About JanSetu AI" />
      <Card className="max-w-3xl space-y-3">
        <p>JanSetu AI is a prototype aimed at reducing repeated paperwork for citizens and
          manual checking for officers.</p>
        <p>Automated checks never approve or reject an application. Only an authorised officer
          can make an official decision.</p>
        <p>All services and policies shown here are samples. No government system, including
          DigiLocker, is connected.</p>
      </Card>
    </>
  );
}

export function Catalogue() {
  const [input, setInput] = useState("");
  const [search, setSearch] = useState({ q: "", page: 1 });
  const query = useQuery({
    queryKey: ["services", search],
    queryFn: async () =>
      (await api.get<Page<ServiceSummary>>("/services", { params: search })).data,
    placeholderData: keepPreviousData,
  });
  return (
    <>
      <PageTitle title="Government services">Demonstration catalogue with sample rules.</PageTitle>
      <form role="search" className="mb-6 flex max-w-xl items-end gap-2"
        onSubmit={(e) => { e.preventDefault(); setSearch({ q: input.trim(), page: 1 }); }}>
        <div className="flex-1">
          <Field label="Search services" value={input} onChange={(e) => setInput(e.target.value)} />
        </div>
        <Button type="submit">Search</Button>
      </form>
      {query.isPending && <Loading />}
      {query.isError && <Alert>{errorMessage(query.error)}</Alert>}
      {query.data?.items.length === 0 && <Empty>No services match your search.</Empty>}
      <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {query.data?.items.map((s) => (
          <li key={s.slug}>
            <Card className="h-full">
              {s.is_sample && <SampleBadge />}
              <h2 className="mt-2 font-semibold">
                <Link to={`/services/${s.slug}`} className="underline">{s.name}</Link>
              </h2>
              <p className="mt-1 text-sm text-slate-600">{s.description}</p>
              <p className="mt-3 text-xs text-slate-500">{s.department}</p>
            </Card>
          </li>
        ))}
      </ul>
    </>
  );
}

export function ServicePage() {
  const { slug = "" } = useParams();
  const query = useQuery({
    queryKey: ["service", slug],
    queryFn: async () =>
      (await api.get<{ service: ServiceDetail }>(`/services/${encodeURIComponent(slug)}`))
        .data.service,
  });
  if (query.isPending) return <Loading />;
  if (query.isError) return <Alert>{errorMessage(query.error)}</Alert>;
  const s = query.data;
  const list = (items: string[]) => (
    <ul className="mt-2 list-disc pl-5 text-sm">{items.map((i) => <li key={i}>{i}</li>)}</ul>
  );
  return (
    <>
      <PageTitle title={s.name}>{s.description}</PageTitle>
      {s.is_sample && (
        <Alert tone="info">Sample service for demonstration. Not an actual government rule.</Alert>
      )}
      <div className="mt-4"><ApplyButton slug={s.slug} /></div>
      <div className="mt-4 grid gap-4 md:grid-cols-2">
        <Card><h2 className="font-semibold">Eligibility</h2>{list(s.eligibility)}</Card>
        <Card><h2 className="font-semibold">Required documents</h2>{list(s.required_documents)}</Card>
        <Card><h2 className="font-semibold">Processing stages</h2>{list(s.processing_stages)}</Card>
        <Card className="space-y-2 text-sm">
          <h2 className="text-base font-semibold">Details</h2>
          <p>{s.instructions}</p>
          <p>Department: {s.department}</p>
          <p>Jurisdiction: {s.jurisdiction}</p>
          <p>Fee: {s.fee_amount ?? "Not officially documented"}
            {s.fee_amount && s.fee_source && ` (source: ${s.fee_source})`}</p>
          {s.policy && (
            <p>Source: {s.policy.title}, version {s.policy.version}. {s.policy.source}.</p>
          )}
        </Card>
      </div>
      <EligibilityChecker key={s.slug} slug={s.slug} fields={s.form_fields} />
    </>
  );
}
