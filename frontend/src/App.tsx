import { lazy, Suspense, useEffect } from "react";
import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import RequireRole from "./components/RequireRole";
import { Loading, PageTitle } from "./components/ui";
import { refreshSession } from "./lib/api";
import Assistant from "./pages/Assistant";
import { ApplicationPage, Applications, Notifications } from "./pages/Applications";
import { Login, Recover, Register } from "./pages/Auth";
import { Departments, Services } from "./pages/Configuration";
import { AdminHome, AdminUsers, AuditLogs, CitizenHome, Profile }
  from "./pages/Portals";
import { OfficerQueue, OfficerReview } from "./pages/Officer";
import Policies from "./pages/Policies";
import { About, Catalogue, Landing, ServicePage } from "./pages/Public";
import { Documents } from "./pages/Vault";

// Charts are large; only administrators download them.
const Analytics = lazy(() => import("./pages/Analytics"));

export default function App() {
  useEffect(() => {
    void refreshSession();
  }, []);
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Landing />} />
        <Route path="about" element={<About />} />
        <Route path="services" element={<Catalogue />} />
        <Route path="services/:slug" element={<ServicePage />} />
        <Route path="login" element={<Login />} />
        <Route path="register" element={<Register />} />
        <Route path="recover" element={<Recover />} />
        <Route element={<RequireRole role="CITIZEN" />}>
          <Route path="citizen" element={<CitizenHome />} />
          <Route path="citizen/assistant" element={<Assistant />} />
          <Route path="citizen/profile" element={<Profile />} />
          <Route path="citizen/documents" element={<Documents />} />
          <Route path="citizen/applications" element={<Applications />} />
          <Route path="citizen/applications/:id" element={<ApplicationPage />} />
          <Route path="citizen/notifications" element={<Notifications />} />
        </Route>
        <Route element={<RequireRole role="OFFICER" />}>
          <Route path="officer" element={<OfficerQueue />} />
          <Route path="officer/applications/:id" element={<OfficerReview />} />
        </Route>
        <Route element={<RequireRole role="ADMIN" />}>
          <Route path="admin" element={<AdminHome />} />
          <Route path="admin/policies" element={<Policies />} />
          <Route path="admin/analytics"
            element={<Suspense fallback={<Loading />}><Analytics /></Suspense>} />
          <Route path="admin/departments" element={<Departments />} />
          <Route path="admin/services" element={<Services />} />
          <Route path="admin/users" element={<AdminUsers />} />
          <Route path="admin/audit" element={<AuditLogs />} />
        </Route>
        <Route path="*" element={<PageTitle title="Page not found" />} />
      </Route>
    </Routes>
  );
}
