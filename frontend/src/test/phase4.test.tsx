import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { api } from "../lib/api";
import { OfficerReview } from "../pages/Officer";
import { useSession } from "../store/session";

describe("officer report", () => {
  it("explains each check and hides withdrawn documents", async () => {
    vi.spyOn(api, "get").mockResolvedValue({ data: { application: {
      id: 1, reference: "JS-10001", service_name: "Sample", status: "OFFICER_REVIEW",
      form_data: {}, form_fields: [], deadline_at: null,
      comments: [], decisions: [], history: [], assigned_to_me: false,
      documents: [{ id: 2, category: "identity", filename: "Consent withdrawn",
        mime_type: "image/png", status: "UPLOADED", accessible: false }],
      report: { completeness: "complete", recommended_action: "Officer review required",
        missing_documents: [], note: "n", generated_at: "", checks: [
          { name: "Address Information", status: "review_required", reason: "differs" }] },
    } } });
    useSession.setState({ user: { id: 3, email: "o@x.invalid", full_name: "O", role: "OFFICER",
      is_active: true } });
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={["/a/1"]}>
          <Routes><Route path="/a/:id" element={<OfficerReview />} /></Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByText(/Review required/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Open |Record decision/ })).not.toBeInTheDocument();
  });
});
