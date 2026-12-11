import { useQuery } from "@tanstack/react-query";
import { Lock, Mail, ShieldCheck } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { ApiError, authApi } from "@/services/api";

export function LoginPage() {
  const { user, login, setup } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/";

  const { data: status } = useQuery({ queryKey: ["auth", "setup-status"], queryFn: authApi.setupStatus });
  const setupMode = status?.setup_required ?? false;

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [token, setToken] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to={from} replace />;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (setupMode && password !== confirm) {
      setError("Passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      if (setupMode) await setup(email, password, token);
      else await login(email, password);
      navigate(from, { replace: true });
    } catch (err) {
      if (err instanceof ApiError && err.details?.length) setError(err.details[0].message);
      else setError(err instanceof Error ? err.message : "Sign in failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-dvh items-center justify-center px-4 py-10">
      <div className="pointer-events-none fixed inset-x-0 top-0 h-72 bg-[radial-gradient(ellipse_at_top,rgb(139_92_246/0.12),transparent_70%)]" />
      <div className="relative w-full max-w-sm animate-pop-in">
        <div className="mb-8 flex flex-col items-center text-center">
          <div className="mb-4 flex size-11 items-center justify-center rounded-xl bg-primary shadow-lg shadow-primary/30">
            <Mail className="size-5 text-white" />
          </div>
          <h1 className="text-xl font-semibold tracking-tight">
            {setupMode ? "Set up MailBox Hub" : "Welcome back"}
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {setupMode
              ? "Create the single owner account for this platform."
              : "Sign in to manage your mailboxes."}
          </p>
        </div>

        <Card className="p-6">
          <form className="space-y-4" onSubmit={onSubmit} noValidate>
            <div className="space-y-1.5">
              <Label htmlFor="email">Email</Label>
              <Input id="email" type="email" autoComplete="username" required value={email}
                onChange={(e) => setEmail(e.target.value)} placeholder="you@yourdomain.com" />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="password">Password</Label>
              <Input id="password" type="password" required value={password}
                autoComplete={setupMode ? "new-password" : "current-password"}
                onChange={(e) => setPassword(e.target.value)} />
              {setupMode && (
                <p className="text-xs text-subtle">At least 12 characters, mixing 3 of: lowercase, uppercase, digits, symbols.</p>
              )}
            </div>
            {setupMode && (
              <>
                <div className="space-y-1.5">
                  <Label htmlFor="confirm">Confirm password</Label>
                  <Input id="confirm" type="password" autoComplete="new-password" required value={confirm}
                    onChange={(e) => setConfirm(e.target.value)} />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="token">Setup token</Label>
                  <Input id="token" type="password" autoComplete="off" required value={token}
                    onChange={(e) => setToken(e.target.value)} placeholder="SETUP_TOKEN from your .env" />
                  {status && !status.setup_enabled && (
                    <p className="text-xs text-amber-400">SETUP_TOKEN is not set on the server. Set it in .env or use the CLI: flask create-owner</p>
                  )}
                </div>
              </>
            )}

            {error && (
              <p role="alert" className="rounded-md border border-destructive/30 bg-destructive-soft px-3 py-2 text-sm text-red-300">
                {error}
              </p>
            )}

            <Button type="submit" className="w-full" loading={busy}>
              {setupMode ? <ShieldCheck /> : <Lock />}
              {setupMode ? "Create owner account" : "Sign in"}
            </Button>
          </form>
        </Card>
        <p className="mt-6 text-center text-xs text-subtle">Private platform · Authorized owner only</p>
      </div>
    </div>
  );
}
