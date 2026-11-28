import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import RequireRole from "../components/RequireRole";
import { api } from "../lib/api";
import type { Role, User } from "../lib/types";
import { Login, Register } from "../pages/Auth";
import { useSession } from "../store/session";

const person = (role: Role): User => ({
  id: 1, email: "x@demo.example", full_name: "X", role, is_active: true,
});

function guarded() {
  return render(
    <MemoryRouter initialEntries={["/admin"]}>
      <Routes>
        <Route path="/login" element={<p>login page</p>} />
        <Route path="/citizen" element={<p>citizen home</p>} />
        <Route element={<RequireRole role="ADMIN" />}>
          <Route path="/admin" element={<p>admin secret</p>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  useSession.setState({ token: null, user: null, ready: true });
  vi.restoreAllMocks();
});

describe("route guard", () => {
  it("sends signed-out visitors to sign in", () => {
    guarded();
    expect(screen.getByText("login page")).toBeInTheDocument();
  });

  it("keeps citizens out of admin pages", () => {
    useSession.getState().signIn("t", person("CITIZEN"));
    guarded();
    expect(screen.queryByText("admin secret")).not.toBeInTheDocument();
    expect(screen.getByText("citizen home")).toBeInTheDocument();
  });

  it("lets administrators in", () => {
    useSession.getState().signIn("t", person("ADMIN"));
    guarded();
    expect(screen.getByText("admin secret")).toBeInTheDocument();
  });
});

describe("auth forms", () => {
  it("validates registration before calling the server", async () => {
    const post = vi.spyOn(api, "post");
    render(<MemoryRouter><Register /></MemoryRouter>);
    await userEvent.type(screen.getByLabelText("Password"), "short");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText("Use at least 10 characters")).toBeInTheDocument();
    expect(post).not.toHaveBeenCalled();
  });

  it("shows the server's sign-in error", async () => {
    vi.spyOn(api, "post").mockRejectedValue({
      response: { data: { error: { message: "Email or password is incorrect." } } },
    });
    render(<MemoryRouter><Login /></MemoryRouter>);
    await userEvent.type(screen.getByLabelText("Email"), "a@demo.example");
    await userEvent.type(screen.getByLabelText("Password"), "whatever-1");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("incorrect");
  });
});
