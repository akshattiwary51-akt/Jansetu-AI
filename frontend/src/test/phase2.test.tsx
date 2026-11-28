import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { api, toAnswers } from "../lib/api";
import type { FormField } from "../lib/types";
import { ApplicationPage } from "../pages/Applications";

const fields: FormField[] = [
  { name: "n", label: "N", type: "number", required: true },
  { name: "b", label: "B", type: "boolean", required: true },
  { name: "t", label: "T", type: "text", required: true },
];

describe("answers", () => {
  it("types values and leaves out blanks", () => {
    expect(toAnswers(fields, { n: "0", b: "false", t: "  " })).toEqual({ n: 0, b: false });
  });
});

describe("draft application", () => {
  it("enables submission only after consent", async () => {
    vi.spyOn(api, "get").mockImplementation(async (url: string) => ({
      data: url === "/documents" ? { items: [] } : { application: {
        id: 1, reference: "JS-10001", status: "DRAFT", service_name: "Sample", form_data: {},
        form_fields: [], required_documents: [], documents: [], history: [], submitted_at: null, verification: null, decisions: [], messages: [],
        missing: { fields: [], documents: [], expired: [] },
      } },
    }));
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={["/a/1"]}>
          <Routes><Route path="/a/:id" element={<ApplicationPage />} /></Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    const button = await screen.findByRole("button", { name: "Submit application" });
    expect(button).toBeDisabled();
    await userEvent.click(screen.getByRole("checkbox", { name: /I consent/ }));
    expect(button).toBeEnabled();
  });
});
