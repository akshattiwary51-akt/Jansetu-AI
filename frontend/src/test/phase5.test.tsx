import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../lib/api";
import Analytics from "../pages/Analytics";
import { OfficerReview } from "../pages/Officer";
import { useSession } from "../store/session";

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

const show = (ui: ReactNode, path = "/a/1") => render(
  <QueryClientProvider client={new QueryClient()}>
    <MemoryRouter initialEntries={[path]}>
      <Routes><Route path="/a/:id" element={ui} /></Routes>
    </MemoryRouter>
  </QueryClientProvider>,
);

const application = (assigned: boolean) => ({
  id: 1, reference: "JS-1", service_name: "Sample", status: "OFFICER_REVIEW", priority: 0,
  form_data: {}, form_fields: [], documents: [], deadline_at: null, comments: [], decisions: [],
  history: [], redacted: false, assigned_to_me: assigned, assigned_to: assigned ? "Me" : null,
  report: { id: 7, completeness: "complete", recommended_action: "Officer review required",
    missing_documents: [], note: "n", generated_at: "", checks: [] },
});

function mockReview(assigned: boolean) {
  useSession.setState({ user: { id: 3, email: "o@x.invalid", full_name: "Me", role: "OFFICER",
    is_active: true } });
  vi.spyOn(api, "get").mockImplementation(async (url: string) => ({
    data: url.endsWith("summary") ? { counts: {}, workload: [], services: [] }
      : { application: application(assigned) },
  }));
}

describe("officer decision", () => {
  it("is not offered until the officer is assigned", async () => {
    mockReview(false);
    show(<OfficerReview />);
    expect(await screen.findByText(/to record a decision/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Record decision" })).not.toBeInTheDocument();
  });

  it("sends the reason, the report seen and the attestation", async () => {
    mockReview(true);
    const post = vi.spyOn(api, "post").mockResolvedValue({
      data: { application: application(true) } });
    show(<OfficerReview />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("radio", { name: "Request correction" }));
    await user.type(screen.getByLabelText(/^Reason/), "Please upload a clearer copy");
    await user.click(screen.getByRole("button", { name: "Record decision" }));
    expect(post).not.toHaveBeenCalled(); // attestation is required
    await user.click(screen.getByLabelText(/I inspected/));
    await user.click(screen.getByRole("button", { name: "Record decision" }));
    expect(post).toHaveBeenCalledWith("/officer/applications/1/decision", {
      decision: "CORRECTION_REQUIRED", reason: "Please upload a clearer copy", report_id: 7,
      documents_reviewed: true });
  });
});

describe("analytics", () => {
  it("labels measured and simulated figures differently", async () => {
    vi.spyOn(api, "get").mockImplementation(async (url, config) => {
      if (url === "/admin/departments") return { data: { items: [] } };
      const simulated = (config?.params as { include_simulated: boolean }).include_simulated;
      return { data: {
        includes_simulated: simulated, simulated_count: simulated ? 4 : 0,
        totals: { applications: 4, pending: 0, approved: 0, rejected: 0, overdue: 0 },
        average_processing_hours: null, correction_rate: null, by_service: [],
        backlog_by_status: [], daily_submissions: [], flags: [], documents: [],
        officer_workload: [],
      } };
    });
    show(<Analytics />);
    expect(await screen.findByText(/^Measured/)).toBeInTheDocument();
    await userEvent.setup().click(screen.getByLabelText("Include simulated demo data"));
    expect(await screen.findByText(/SIMULATED DATA INCLUDED: 4 of 4/)).toBeInTheDocument();
  });
});
