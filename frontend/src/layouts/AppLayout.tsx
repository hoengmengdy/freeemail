import {
  Inbox,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Mail,
  Menu,
  Settings,
  Sparkles,
  X,
} from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/hooks/useAuth";
import { useRealtimeStatus } from "@/hooks/useRealtime";
import { cn } from "@/lib/utils";
import { systemApi } from "@/services/api";

/** Phone bottom bar: the four most used pages plus "More". */
const TABS = [
  { to: "/inbox", label: "Inbox", icon: Inbox, badge: "unread" as const },
  { to: "/otp", label: "Codes", icon: KeyRound, badge: "otp" as const },
  { to: "/generator", label: "Create", icon: Sparkles },
  { to: "/mailboxes", label: "Addresses", icon: Mail },
];

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/generator", label: "Generator", icon: Sparkles },
  { to: "/mailboxes", label: "Mailboxes", icon: Mail },
  { to: "/inbox", label: "Inbox", icon: Inbox, badge: "unread" as const },
  { to: "/otp", label: "OTP Center", icon: KeyRound, badge: "otp" as const },
  { to: "/settings", label: "Settings", icon: Settings },
];

function Logo() {
  return (
    <div className="flex items-center gap-2.5 px-2">
      <div className="flex size-8 items-center justify-center rounded-lg bg-primary shadow-lg shadow-primary/25">
        <Mail className="size-4 text-white" />
      </div>
      <span className="font-semibold tracking-tight">MailBox Hub</span>
    </div>
  );
}

function ConnectionDot() {
  const status = useRealtimeStatus();
  const label = status === "connected" ? "Live" : status === "connecting" ? "Connecting" : "Offline";
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground" title={`Realtime: ${label}`}>
      <span
        className={cn(
          "size-2 rounded-full",
          status === "connected" ? "bg-success" : status === "connecting" ? "bg-warning animate-pulse" : "bg-subtle",
        )}
      />
      {label}
    </span>
  );
}

function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const { data: stats } = useQuery({ queryKey: ["stats"], queryFn: systemApi.stats, refetchInterval: 60_000 });
  const badges = { unread: stats?.unread_messages ?? 0, otp: stats?.live_otp ?? 0 };

  return (
    <div className="flex h-full flex-col">
      <div className="flex h-16 items-center px-4">
        <Logo />
      </div>
      <nav className="flex-1 space-y-0.5 px-3 py-2">
        {NAV.map(({ to, label, icon: Icon, end, badge }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={onNavigate}
            className={({ isActive }) =>
              cn(
                "group flex h-9 max-lg:h-11 items-center gap-3 rounded-md px-3 text-sm font-medium transition-colors",
                isActive
                  ? "bg-primary-soft text-foreground"
                  : "text-muted-foreground hover:bg-card-hover hover:text-foreground",
              )
            }
          >
            {({ isActive }) => (
              <>
                <Icon className={cn("size-4", isActive ? "text-violet-400" : "")} />
                <span className="flex-1">{label}</span>
                {badge && badges[badge] > 0 && (
                  <span className="rounded-full bg-primary px-1.5 text-[10px] font-semibold leading-4 text-white tabular">
                    {badges[badge] > 99 ? "99+" : badges[badge]}
                  </span>
                )}
              </>
            )}
          </NavLink>
        ))}
      </nav>
      <div className="border-t border-border p-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
        <div className="mb-2 flex items-center justify-between px-2">
          <ConnectionDot />
        </div>
        <div className="flex items-center gap-2 rounded-lg px-2 py-1.5">
          <div className="flex size-8 shrink-0 items-center justify-center rounded-full bg-elevated text-xs font-semibold uppercase">
            {user?.email.slice(0, 2)}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-medium">{user?.email}</p>
            <p className="text-[11px] text-subtle">Owner</p>
          </div>
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label="Sign out"
            title="Sign out"
            onClick={async () => {
              await logout();
              navigate("/login", { replace: true });
            }}
          >
            <LogOut />
          </Button>
        </div>
      </div>
    </div>
  );
}

function BottomNav({ onMore }: { onMore: () => void }) {
  const { data: stats } = useQuery({ queryKey: ["stats"], queryFn: systemApi.stats, refetchInterval: 60_000 });
  const badges = { unread: stats?.unread_messages ?? 0, otp: stats?.live_otp ?? 0 };
  const item = "relative flex h-16 flex-1 flex-col items-center justify-center gap-1 text-[11px] font-medium cursor-pointer active:bg-card-hover";
  return (
    <nav
      aria-label="Main"
      className="fixed inset-x-0 bottom-0 z-30 flex border-t border-border bg-sidebar pb-[env(safe-area-inset-bottom)] lg:hidden"
    >
      {TABS.map(({ to, label, icon: Icon, badge }) => (
        <NavLink key={to} to={to} className={({ isActive }) => cn(item, isActive ? "text-violet-400" : "text-muted-foreground")}>
          <span className="relative">
            <Icon className="size-5" />
            {badge && badges[badge] > 0 && (
              <span className="absolute -right-3 -top-1.5 min-w-4 rounded-full bg-primary px-1 text-center text-[10px] font-semibold leading-4 text-white tabular">
                {badges[badge] > 99 ? "99+" : badges[badge]}
              </span>
            )}
          </span>
          {label}
        </NavLink>
      ))}
      <button type="button" onClick={onMore} aria-label="Open menu" className={cn(item, "text-muted-foreground")}>
        <Menu className="size-5" />
        More
      </button>
    </nav>
  );
}

export function AppLayout() {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  useEffect(() => setOpen(false), [location.pathname]);
  useEffect(() => window.scrollTo(0, 0), [location.pathname]);

  // A tapped notification asks the open app to show that email.
  useEffect(() => {
    if (!("serviceWorker" in navigator)) return;
    const onMessage = (e: MessageEvent) => {
      const url = e.data?.type === "open" ? e.data.url : null;
      if (typeof url === "string" && /^\/(?!\/)/.test(url)) navigate(url);
    };
    navigator.serviceWorker.addEventListener("message", onMessage);
    return () => navigator.serviceWorker.removeEventListener("message", onMessage);
  }, [navigate]);

  return (
    <div className="min-h-dvh">
      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 border-r border-border bg-sidebar lg:block">
        <SidebarContent />
      </aside>

      {/* Mobile top bar */}
      <header className="sticky top-0 z-30 flex h-[calc(3.5rem+env(safe-area-inset-top))] items-center justify-between border-b border-border bg-sidebar/90 px-2 pr-4 pt-[env(safe-area-inset-top)] backdrop-blur lg:hidden">
        <Logo />
        <ConnectionDot />
      </header>
      <BottomNav onMore={() => setOpen(true)} />

      {/* Mobile drawer */}
      {open && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div className="absolute inset-0 bg-black/70 animate-fade-in" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 max-w-[85vw] border-r border-border bg-sidebar pt-[env(safe-area-inset-top)] animate-pop-in">
            <Button
              variant="ghost"
              size="icon-sm"
              className="absolute right-3 top-[calc(0.75rem+env(safe-area-inset-top))]"
              aria-label="Close menu"
              onClick={() => setOpen(false)}
            >
              <X />
            </Button>
            <SidebarContent onNavigate={() => setOpen(false)} />
          </aside>
        </div>
      )}

      <main className="lg:pl-60">
        <div className="mx-auto w-full max-w-7xl px-3 pt-4 pb-[calc(5.5rem+env(safe-area-inset-bottom))] sm:px-6 lg:px-8 lg:py-8">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
