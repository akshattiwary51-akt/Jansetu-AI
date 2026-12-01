import { Navigate, Outlet, useLocation } from "react-router-dom";
import { homeFor } from "../lib/routes";
import type { Role } from "../lib/types";
import { useSession } from "../store/session";
import { Loading } from "./ui";

/** Navigation convenience only. The server enforces authorisation on every request. */
export default function RequireRole({ role }: { role?: Role }) {
  const { user, ready } = useSession();
  const location = useLocation();
  if (!ready) return <Loading label="Restoring your session…" />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (role && user.role !== role) return <Navigate to={homeFor(user.role)} replace />;
  return <Outlet />;
}
