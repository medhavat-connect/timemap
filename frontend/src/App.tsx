import type { ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components";
import { AuthProvider, LicenseProvider, useAuth, useLicense } from "./context";
import {
  AdminPage,
  ApprovalsPage,
  DashboardPage,
  LeaveHolidaysPage,
  LoginPage,
  SetupWizardPage,
  TimesheetPage,
} from "./pages";

function FullPageLoader() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F4F6FA]">
      <div className="neu-card flex items-center gap-3 px-6 py-4">
        <span className="h-4 w-4 animate-spin rounded-full border-2 border-[#1B3863] border-t-transparent" />
        <span className="text-sm font-semibold text-[#1B3863]">Loading Timemap...</span>
      </div>
    </div>
  );
}

function ProtectedRoute({ children }: { children: ReactNode }) {
  const { setupStatus, loading: licenseLoading } = useLicense();
  const { user, loading: authLoading } = useAuth();

  if (licenseLoading || authLoading) return <FullPageLoader />;
  if (setupStatus && !setupStatus.is_initialized) {
    return <Navigate to="/setup" replace />;
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return <AppShell>{children}</AppShell>;
}

function PublicAuthRoute({ children }: { children: ReactNode }) {
  const { setupStatus, loading: licenseLoading } = useLicense();
  const { user, loading: authLoading } = useAuth();

  if (licenseLoading || authLoading) return <FullPageLoader />;
  if (setupStatus && !setupStatus.is_initialized) {
    return <Navigate to="/setup" replace />;
  }
  if (user) {
    return <Navigate to="/" replace />;
  }
  return <>{children}</>;
}

function SetupRoute() {
  const { setupStatus, loading } = useLicense();
  if (loading) return <FullPageLoader />;
  if (setupStatus?.is_initialized) {
    return <Navigate to="/login" replace />;
  }
  return <SetupWizardPage />;
}

export function App() {
  return (
    <BrowserRouter>
      <LicenseProvider>
        <AuthProvider>
          <Routes>
            <Route path="/setup" element={<SetupRoute />} />
            <Route
              path="/login"
              element={
                <PublicAuthRoute>
                  <LoginPage />
                </PublicAuthRoute>
              }
            />
            <Route
              path="/"
              element={
                <ProtectedRoute>
                  <DashboardPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/timesheets"
              element={
                <ProtectedRoute>
                  <TimesheetPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/leaves"
              element={
                <ProtectedRoute>
                  <LeaveHolidaysPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/approvals"
              element={
                <ProtectedRoute>
                  <ApprovalsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/admin"
              element={
                <ProtectedRoute>
                  <AdminPage />
                </ProtectedRoute>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </AuthProvider>
      </LicenseProvider>
    </BrowserRouter>
  );
}

export default App;
