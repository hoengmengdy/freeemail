import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { lazy, Suspense, type ReactNode } from "react";
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Toaster } from "sonner";
import { Button } from "@/components/ui/button";
import { AuthProvider, useAuth } from "@/hooks/useAuth";
import { RealtimeProvider } from "@/hooks/useRealtime";
import { AppLayout } from "@/layouts/AppLayout";
import { LoginPage } from "@/pages/LoginPage";
import { ApiError } from "@/services/api";

const DashboardPage = lazy(() => import("@/pages/DashboardPage").then((m) => ({ default: m.DashboardPage })));
const GeneratorPage = lazy(() => import("@/pages/GeneratorPage").then((m) => ({ default: m.GeneratorPage })));
const MailboxesPage = lazy(() => import("@/pages/MailboxesPage").then((m) => ({ default: m.MailboxesPage })));
const InboxPage = lazy(() => import("@/pages/InboxPage").then((m) => ({ default: m.InboxPage })));
const OTPPage = lazy(() => import("@/pages/OTPPage").then((m) => ({ default: m.OTPPage })));
const SettingsPage = lazy(() => import("@/pages/SettingsPage").then((m) => ({ default: m.SettingsPage })));

function PageLoader() {
  return (
    <div className="flex justify-center py-24">
      <Loader2 className="size-5 animate-spin text-primary" />
    </div>
  );
}

export function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 15_000,
        refetchOnWindowFocus: true,
        retry: (count, err) => !(err instanceof ApiError && err.status >= 400 && err.status < 500) && count < 2,
      },
      mutations: { retry: false },
    },
  });
}

function ProtectedRoute({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) {
    return (
      <div className="flex min-h-dvh items-center justify-center">
        <Loader2 className="size-6 animate-spin text-primary" />
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  return <RealtimeProvider enabled>{children}</RealtimeProvider>;
}

function NotFound() {
  return (
    <div className="flex flex-col items-center py-24 text-center">
      <p className="text-5xl font-semibold text-subtle">404</p>
      <p className="mt-3 text-muted-foreground">This page does not exist.</p>
      <Button asChild className="mt-6"><Link to="/">Back to dashboard</Link></Button>
    </div>
  );
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        element={
          <ProtectedRoute>
            <AppLayout />
          </ProtectedRoute>
        }
      >
        <Route index element={<Suspense fallback={<PageLoader />}><DashboardPage /></Suspense>} />
        <Route path="generator" element={<Suspense fallback={<PageLoader />}><GeneratorPage /></Suspense>} />
        <Route path="mailboxes" element={<Suspense fallback={<PageLoader />}><MailboxesPage /></Suspense>} />
        <Route path="inbox" element={<Suspense fallback={<PageLoader />}><InboxPage /></Suspense>} />
        <Route path="inbox/:messageId" element={<Suspense fallback={<PageLoader />}><InboxPage /></Suspense>} />
        <Route path="otp" element={<Suspense fallback={<PageLoader />}><OTPPage /></Suspense>} />
        <Route path="settings" element={<Suspense fallback={<PageLoader />}><SettingsPage /></Suspense>} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}

const queryClient = createQueryClient();

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
        <Toaster
          theme="dark"
          position="bottom-right"
          mobileOffset={{ bottom: "calc(5rem + env(safe-area-inset-bottom))" }}
          toastOptions={{
            style: { background: "#18181b", border: "1px solid rgba(255,255,255,0.1)", color: "#fafafa" },
          }}
        />
      </AuthProvider>
    </QueryClientProvider>
  );
}
