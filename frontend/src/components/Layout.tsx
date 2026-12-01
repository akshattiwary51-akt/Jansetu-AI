import { Suspense, useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { errorMessage, signOut } from "../lib/api";
import { homeFor } from "../lib/routes";
import { useSession } from "../store/session";
import { Alert, Button, buttonStyles, cn, Loading } from "./ui";

export default function Layout() {
  const user = useSession((s) => s.user);
  const navigate = useNavigate();
  const [error, setError] = useState("");

  const links: [string, string][] = [["/services", "Services"], ["/about", "About"]];
  if (user) links.unshift([homeFor(user.role), "Dashboard"]);
  if (user?.role === "CITIZEN") {
    links.push(["/citizen/assistant", "Assistant"], ["/citizen/applications", "My applications"], ["/citizen/documents", "Documents"],
      ["/citizen/notifications", "Notifications"], ["/citizen/profile", "Profile"]);
  }
  if (user?.role === "ADMIN") links.push(["/admin/analytics", "Analytics"], ["/admin/users", "Users"],
    ["/admin/departments", "Departments"], ["/admin/services", "Rules"],
    ["/admin/policies", "Policies"], ["/admin/audit", "Audit log"]);

  async function leave() {
    try {
      await signOut();
      navigate("/");
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:bg-white focus:p-2">
        Skip to content
      </a>
      <div className="h-1 bg-gradient-to-r from-saffron-500 via-white to-leaf-600" />
      <header className="bg-navy-900 text-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <Link to="/" className="text-lg font-bold">JanSetu AI</Link>
          <nav aria-label="Main" className="flex flex-wrap gap-4 text-sm">
            {links.map(([to, label]) => (
              <NavLink key={to} to={to} end
                className={({ isActive }) => (isActive ? "underline underline-offset-4" : "")}>
                {label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3 text-sm">
            {user ? (
              <>
                <Link to="/account" title="Account and password">{user.full_name}</Link>
                <Button variant="accent" onClick={leave}>Sign out</Button>
              </>
            ) : (
              <>
                <Link to="/login">Sign in</Link>
                <Link to="/register" className={cn(buttonStyles({ variant: "accent" }))}>
                  Register
                </Link>
              </>
            )}
          </div>
        </div>
      </header>
      <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">
        {error && <Alert>{error}</Alert>}
        <Suspense fallback={<Loading />}><Outlet /></Suspense>
      </main>
      <footer className="border-t border-slate-200 px-4 py-4 text-center text-sm text-slate-600">
        Prototype with synthetic data. Not an official government website.
      </footer>
    </div>
  );
}
