import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { api } from "../lib/api";
import Assistant from "../pages/Assistant";

describe("assistant", () => {
  it("shows the source and carries context into the next message", async () => {
    const post = vi.spyOn(api, "post").mockResolvedValue({ data: {
      reply: "To check eligibility: income?", confidence: null, mode: "rules", service: null,
      context: { pending: "annual_income" }, suggestions: [],
      sources: [{ document: "SAMPLE policy", version: 2, section: "Eligibility", page: 3,
        sample: true, excerpt: null }],
    } });
    render(<MemoryRouter><Assistant /></MemoryRouter>);
    const input = screen.getByLabelText("Your question");
    await userEvent.type(input, "am I eligible{Enter}");
    expect(await screen.findByText(/SAMPLE policy, version 2, Eligibility, page 3/))
      .toBeInTheDocument();
    await userEvent.type(input, "100{Enter}");
    expect(post).toHaveBeenLastCalledWith("/assistant/messages",
      { message: "100", language: "en", context: { pending: "annual_income" } },
      expect.anything());
  });
});
