import { useQuery } from "@tanstack/react-query";
import {
  Activity as ActivityIcon,
  ArrowRight,
  Clock,
  Inbox,
  KeyRound,
  Mail,
  MailCheck,
  Settings,
  Sparkles,
  Trash2,
} from "lucide-react";
import { Link } from "react-router-dom";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { EmptyState } from "@/components/EmptyState";
import { PageHeader } from "@/components/PageHeader";
import { StatCard } from "@/components/StatCard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useNow } from "@/hooks/useNow";
import { formatTime, timeAgo } from "@/lib/utils";
import { messagesApi, systemApi } from "@/services/api";
import type { Activity, UsagePoint } from "@/types";

const ACTION_LABELS: Record<string, string> = {
  "auth.login": "Signed in",
  "auth.logout": "Signed out",
  "auth.setup": "Owner account created",
  "auth.login_failed": "Failed sign-in attempt",
  "auth.password_changed": "Password changed",
  "domain.created": "Domain added",
  "domain.verify": "Domain verification run",
  "domain.deleted": "Domain removed",
  "mailbox.created": "Mailbox created",
  "mailbox.bulk_created": "Mailboxes generated",
  "mailbox.deleted": "Mailbox deleted",
  "mailbox.bulk_deleted": "Mailboxes deleted",
  "mailbox.updated": "Mailbox updated",
  "mailbox.exported": "Mailboxes exported",
  "settings.updated": "Settings updated",
};

function describe(a: Activity): string {
  const d = a.details as Record<string, string | number>;
  return d.address?.toString() ?? d.domain?.toString() ?? (d.count !== undefined ? `${d.count} item(s)` : "");
}

function UsageChart({ data }: { data: UsagePoint[] }) {
  const rows = data.map((p) => ({ ...p, label: formatTime(p.bucket) }));
  return (
    <ResponsiveContainer width="100%" height={240}>
      <AreaChart data={rows} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
        <defs>
          <linearGradient id="recv" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#8b5cf6" stopOpacity={0.35} />
            <stop offset="100%" stopColor="#8b5cf6" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid stroke="rgba(255,255,255,0.05)" vertical={false} />
        <XAxis dataKey="label" tick={{ fill: "#71717a", fontSize: 11 }} tickLine={false} axisLine={false} interval={3} />
        <YAxis allowDecimals={false} tick={{ fill: "#71717a", fontSize: 11 }} tickLine={false} axisLine={false} />
        <Tooltip
          cursor={{ stroke: "rgba(255,255,255,0.1)" }}
          contentStyle={{ background: "#18181b", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 8, fontSize: 12 }}
          labelStyle={{ color: "#a1a1aa" }}
        />
        <Area type="monotone" dataKey="received" name="Received" stroke="#8b5cf6" strokeWidth={2} fill="url(#recv)" />
        <Area type="monotone" dataKey="otp" name="OTP" stroke="#a1a1aa" strokeWidth={1.5} fill="transparent" />
      </AreaChart>
    </ResponsiveContainer>
  );
}

const QUICK = [
  { to: "/generator", label: "Generate addresses", icon: Sparkles },
  { to: "/inbox", label: "Open inbox", icon: Inbox },
  { to: "/otp", label: "OTP Center", icon: KeyRound },
  { to: "/settings", label: "Domains & settings", icon: Settings },
];

export function DashboardPage() {
  const now = useNow(30_000);
  const stats = useQuery({ queryKey: ["stats"], queryFn: systemApi.stats, refetchInterval: 30_000 });
  const recent = useQuery({ queryKey: ["messages", "recent"], queryFn: () => messagesApi.list({ per_page: 6 }) });
  const activity = useQuery({ queryKey: ["activity", "recent"], queryFn: () => systemApi.activity({ per_page: 8 }) });
  const s = stats.data;

  return (
    <div className="animate-fade-in">
      <PageHeader
        title="Dashboard"
        description="Overview of your mailboxes and incoming mail."
        actions={
          <Button asChild>
            <Link to="/generator">
              <Sparkles /> Generate
            </Link>
          </Button>
        }
      />

      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-5">
        <StatCard label="Email addresses" value={s?.total_mailboxes} icon={Mail} loading={stats.isLoading} accent />
        <StatCard label="Active mailboxes" value={s?.active_mailboxes} icon={MailCheck} loading={stats.isLoading} />
        <StatCard label="Received messages" value={s?.received_messages} hint={s ? `${s.live_messages} in inbox now` : undefined} icon={Inbox} loading={stats.isLoading} />
        <StatCard label="Detected OTP" value={s?.detected_otp} hint={s ? `${s.live_otp} active` : undefined} icon={KeyRound} loading={stats.isLoading} />
        <StatCard className="max-lg:col-span-2" label="Expired messages" value={s?.expired_messages} icon={Trash2} loading={stats.isLoading} />
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Email usage</CardTitle>
            <CardDescription>Messages received per hour, last 24 hours</CardDescription>
          </CardHeader>
          <CardContent>
            {stats.isLoading ? <Skeleton className="h-60 w-full" /> : <UsageChart data={s?.usage_chart ?? []} />}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Quick actions</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-2">
            {QUICK.map(({ to, label, icon: Icon }) => (
              <Link
                key={to}
                to={to}
                className="group flex items-center gap-3 rounded-lg border border-border bg-background/40 px-3 py-2.5 text-sm transition-colors hover:border-border-strong hover:bg-card-hover"
              >
                <Icon className="size-4 text-violet-400" />
                <span className="flex-1">{label}</span>
                <ArrowRight className="size-4 text-subtle transition-transform group-hover:translate-x-0.5" />
              </Link>
            ))}
          </CardContent>
        </Card>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex-row items-center justify-between">
            <div>
              <CardTitle>Recent emails</CardTitle>
              <CardDescription>Messages auto-delete after the retention window</CardDescription>
            </div>
            <Button variant="ghost" size="sm" asChild>
              <Link to="/inbox">
                View all <ArrowRight />
              </Link>
            </Button>
          </CardHeader>
          <CardContent className="p-0">
            {recent.isLoading ? (
              <div className="space-y-2 p-5 pt-0">
                {[0, 1, 2].map((i) => <Skeleton key={i} className="h-12 w-full" />)}
              </div>
            ) : recent.data?.items.length ? (
              <ul className="divide-y divide-border">
                {recent.data.items.map((m) => (
                  <li key={m.id}>
                    <Link to={`/inbox/${m.id}`} className="flex items-center gap-3 px-5 py-3 transition-colors hover:bg-card-hover">
                      <span className={`size-2 shrink-0 rounded-full ${m.is_read ? "bg-transparent" : "bg-primary"}`} />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <p className="truncate text-sm font-medium">{m.sender_name || m.sender}</p>
                          {m.otp && <Badge className="font-mono">{m.otp}</Badge>}
                        </div>
                        <p className="truncate text-xs text-muted-foreground">{m.subject}</p>
                      </div>
                      <span className="shrink-0 text-xs text-subtle">{timeAgo(m.received_at, now)}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState icon={Inbox} title="No emails yet" description="Messages sent to your generated addresses appear here in real time." />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Recent activity</CardTitle>
          </CardHeader>
          <CardContent>
            {activity.isLoading ? (
              <div className="space-y-3">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-8 w-full" />)}</div>
            ) : activity.data?.items.length ? (
              <ol className="space-y-3">
                {activity.data.items.map((a) => (
                  <li key={a.id} className="flex gap-3">
                    <div className="mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full bg-background/60">
                      <ActivityIcon className="size-3 text-muted-foreground" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm">{ACTION_LABELS[a.action] ?? a.action}</p>
                      <p className="truncate text-xs text-subtle">
                        {describe(a)} {describe(a) && "·"} <Clock className="inline size-3" /> {timeAgo(a.created_at, now)}
                      </p>
                    </div>
                  </li>
                ))}
              </ol>
            ) : (
              <p className="text-sm text-muted-foreground">No activity yet.</p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
