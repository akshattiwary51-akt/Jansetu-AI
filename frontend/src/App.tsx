import { lazy, useEffect } from "react";
import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import RequireRole from "./components/RequireRole";
import { PageTitle } from "./components/ui";
import { refreshSession } from "./lib/api";
import Assistant from "./pages/Assistant";
import { ApplicationPage, Applications, Notifications } from "./pages/Applications";
import { Login, Recover, Register } from "./pages/Auth";
import { AdminHome, AdminUsers, AuditLogs, CitizenHome, Profile }
  from "./pages/Portals";
import { About, Catalogue, Landing, ServicePage } from "./pages/Public";
import { Documents } from "./pages/Vault";

// Staff pages (and the chart library) are downloaded only when opened.
const Account = lazy(() => import("./pages/Account"));
const Analytics = lazy(() => import("./pages/Analytics"));
const Policies = lazy(() => import("./pages/Policies"));
const OfficerQueue = lazy(async () => ({
  default: (await import("./pages/Officer")).OfficerQueue }));
const OfficerReview = lazy(async () => ({
  default: (await import("./pages/Officer")).OfficerReview }));
const Departments = lazy(async () => ({
  default: (await import("./pages/Configuration")).Departments }));
const Services = lazy(async () => ({
  default: (await import("./pages/Configuration")).Services }));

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
          <Route path="admin/analytics" element={<Analytics />} />
          <Route path="admin/departments" element={<Departments />} />
          <Route path="admin/services" element={<Services />} />
          <Route path="admin/users" element={<AdminUsers />} />
          <Route path="admin/audit" element={<AuditLogs />} />
        </Route>
        <Route element={<RequireRole />}>
          <Route path="account" element={<Account />} />
        </Route>
        <Route path="*" element={<PageTitle title="Page not found" />} />
      </Route>
    </Routes>
  );
}
