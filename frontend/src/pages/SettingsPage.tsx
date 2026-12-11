import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bell,
  CheckCircle2,
  Clock,
  Database,
  Globe,
  HardDrive,
  KeyRound,
  Mail,
  Plus,
  RefreshCw,
  Server,
  Shield,
  Trash2,
  XCircle,
} from "lucide-react";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { CopyButton } from "@/components/CopyButton";
import { NotificationsTab } from "@/components/Notifications";
import { EmptyState } from "@/components/EmptyState";
import { PageHeader } from "@/components/PageHeader";
import { StatusBadge } from "@/components/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, NativeSelect, Textarea } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAuth } from "@/hooks/useAuth";
import { cn, formatBytes, formatDateTime } from "@/lib/utils";
import { ApiError, authApi, domainsApi, systemApi } from "@/services/api";
import type { Domain, Settings } from "@/types";

function DnsRow({ type, host, value, ok }: { type: string; host: string; value: string; ok?: boolean }) {
  return (
    <div className="grid grid-cols-[48px_1fr_auto] items-center gap-2 rounded-md border border-border bg-background/50 px-3 py-2 text-xs sm:grid-cols-[56px_120px_1fr_auto]">
      <span className="font-semibold text-violet-300">{type}</span>
      <span className="hidden font-mono text-muted-foreground sm:block">{host}</span>
      <span className="min-w-0 truncate font-mono" title={value}>{value}</span>
      <div className="flex items-center gap-1">
        {ok !== undefined && (ok ? <CheckCircle2 className="size-4 text-success" /> : <XCircle className="size-4 text-subtle" />)}
        <CopyButton value={value} className="size-7" toastLabel="Record copied" />
      </div>
    </div>
  );
}

function DomainCard({ domain, expectedMx, onDelete }: { domain: Domain; expectedMx: Record<string, string[]>; onDelete: (d: Domain) => void }) {
  const qc = useQueryClient();
  const verify = useMutation({
    mutationFn: () => domainsApi.verify(domain.id),
    onSuccess: ({ domain: d }) => {
      qc.invalidateQueries({ queryKey: ["domains"] });
      if (d.status === "verified") toast.success(`${d.domain_name} verified`);
      else toast.error("DNS records not found yet. Changes can take a few minutes to propagate.");
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const check = domain.last_check;
  const mxHosts = expectedMx[domain.provider] ?? [];

  return (
    <Card className="p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <Globe className="size-4 text-violet-400" />
            <p className="truncate font-medium">{domain.domain_name}</p>
            <StatusBadge status={domain.status} />
          </div>
          <p className="mt-1 text-xs text-subtle">
            {domain.provider} · {domain.mailbox_count ?? 0} mailbox(es)
            {domain.verified_at && ` · verified ${formatDateTime(domain.verified_at)}`}
          </p>
        </div>
        <div className="flex gap-1">
          <Button size="sm" variant="secondary" loading={verify.isPending} onClick={() => verify.mutate()}>
            <RefreshCw /> Verify DNS
          </Button>
          <Button size="icon-sm" variant="destructive-ghost" aria-label="Remove domain" onClick={() => onDelete(domain)}>
            <Trash2 />
          </Button>
        </div>
      </div>

      {domain.status !== "verified" && (
        <div className="mt-4 space-y-2">
          <p className="text-xs text-muted-foreground">Add these records at your DNS provider (e.g. Cloudflare DNS), then click Verify DNS:</p>
          <DnsRow type="TXT" host="@" value={domain.verification_txt_record} ok={check?.txt_ok} />
          {mxHosts.map((mx) => (
            <DnsRow key={mx} type="MX" host="@" value={mx} ok={check ? check.found_mx.includes(mx) : undefined} />
          ))}
          {check && (
            <p className="text-xs text-subtle">
              Last check {formatDateTime(check.checked_at)} · MX found: {check.found_mx.length ? check.found_mx.join(", ") : "none"}
            </p>
          )}
        </div>
      )}
    </Card>
  );
}

function DomainsTab() {
  const qc = useQueryClient();
  const domains = useQuery({ queryKey: ["domains"], queryFn: domainsApi.list });
  const [name, setName] = useState("");
  const [provider, setProvider] = useState("");
  const [pendingDelete, setPendingDelete] = useState<Domain | null>(null);

  const add = useMutation({
    mutationFn: () => domainsApi.create(name, provider || undefined),
    onSuccess: ({ domain }) => {
      toast.success(`${domain.domain_name} added. Publish the DNS records to verify it.`);
      setName("");
      qc.invalidateQueries({ queryKey: ["domains"] });
    },
    onError: (e: Error) => toast.error(e instanceof ApiError && e.details?.length ? e.details[0].message : e.message),
  });

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Add a custom domain</CardTitle>
          <CardDescription>Use a domain you own. Public providers like Gmail or Outlook cannot be added.</CardDescription>
        </CardHeader>
        <CardContent>
          <form className="flex flex-col gap-2 sm:flex-row" onSubmit={(e) => { e.preventDefault(); if (name.trim()) add.mutate(); }}>
            <Input placeholder="mail.yourdomain.com" value={name} onChange={(e) => setName(e.target.value)} aria-label="Domain name" className="sm:flex-1" />
            <NativeSelect value={provider} onChange={(e) => setProvider(e.target.value)} aria-label="Inbound provider" className="sm:w-48">
              <option value="">Default provider</option>
              <option value="mailgun">Mailgun</option>
              <option value="cloudflare">Cloudflare Email Routing</option>
            </NativeSelect>
            <Button type="submit" loading={add.isPending} disabled={!name.trim()}>
              <Plus /> Add domain
            </Button>
          </form>
        </CardContent>
      </Card>

      {domains.isLoading ? (
        <Skeleton className="h-40 w-full rounded-xl" />
      ) : domains.data?.items.length ? (
        domains.data.items.map((d) => <DomainCard key={d.id} domain={d} expectedMx={domains.data.expected_mx} onDelete={setPendingDelete} />)
      ) : (
        <Card><EmptyState icon={Globe} title="No domains yet" description="Add the domain you purchased to start generating addresses." /></Card>
      )}

      <ConfirmDialog
        open={!!pendingDelete}
        onOpenChange={(o) => !o && setPendingDelete(null)}
        title={`Remove ${pendingDelete?.domain_name}?`}
        description={
          pendingDelete?.mailbox_count
            ? `This also deletes its ${pendingDelete.mailbox_count} mailbox(es) and their messages.`
            : "The domain will be removed from MailBox Hub. DNS records are not changed."
        }
        confirmLabel="Remove domain"
        onConfirm={async () => {
          if (!pendingDelete) return;
          try {
            await domainsApi.remove(pendingDelete.id, (pendingDelete.mailbox_count ?? 0) > 0);
            toast.success("Domain removed");
            qc.invalidateQueries({ queryKey: ["domains"] });
            qc.invalidateQueries({ queryKey: ["mailboxes"] });
            qc.invalidateQueries({ queryKey: ["stats"] });
          } catch (e) {
            toast.error((e as Error).message);
            throw e;
          }
        }}
      />
    </div>
  );
}

function StatusLine({ ok, label, detail }: { ok: boolean | undefined; label: string; detail?: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3 py-2.5">
      <span className="text-sm">{label}</span>
      <span className="flex items-center gap-2 text-right text-xs text-muted-foreground">
        {detail}
        {ok === undefined ? null : ok ? <Badge variant="success">OK</Badge> : <Badge variant="destructive">Attention</Badge>}
      </span>
    </div>
  );
}

function ProviderTab() {
  const health = useQuery({ queryKey: ["system-health"], queryFn: systemApi.health });
  const p = health.data?.email_provider;
  const webhookUrl = `${window.location.origin}${p?.webhook_path ?? "/api/webhooks/inbound"}`;
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>Inbound provider</CardTitle>
          <CardDescription>Secrets are configured in the server environment and are never shown here.</CardDescription>
        </CardHeader>
        <CardContent className="divide-y divide-border">
          <StatusLine ok={undefined} label="Active provider" detail={<span className="font-medium capitalize text-foreground">{p?.name ?? "…"}</span>} />
          <StatusLine ok={p?.webhook_secret_configured} label="Webhook signing secret" detail={p?.webhook_secret_configured ? "Configured" : "Missing"} />
          <div className="py-2.5">
            <p className="mb-1.5 text-sm">Webhook URL</p>
            <div className="flex items-center gap-1 rounded-md border border-border bg-background/50 px-3 py-1.5">
              <span className="min-w-0 flex-1 truncate font-mono text-xs">{webhookUrl}</span>
              <CopyButton value={webhookUrl} className="size-7" toastLabel="Webhook URL copied" />
            </div>
          </div>
          <div className="py-2.5">
            <p className="mb-1.5 text-sm">Expected MX hosts</p>
            <p className="font-mono text-xs text-muted-foreground">{p?.expected_mx.join(", ") || "—"}</p>
          </div>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Setup checklist</CardTitle>
        </CardHeader>
        <CardContent>
          <ol className="list-decimal space-y-2 pl-5 text-sm text-muted-foreground">
            <li>Add your domain in <span className="text-foreground">Domains</span> and publish the TXT + MX records.</li>
            <li><span className="text-foreground">Mailgun:</span> add the domain in Mailgun, then create an Inbound Route: <code className="text-violet-300">match_recipient(".*@yourdomain.com")</code> → <code className="text-violet-300">forward("{webhookUrl}")</code>.</li>
            <li>Copy the Mailgun <span className="text-foreground">HTTP webhook signing key</span> into <code className="text-violet-300">MAILGUN_WEBHOOK_SIGNING_KEY</code> on the server.</li>
            <li><span className="text-foreground">Cloudflare alternative:</span> enable Email Routing, create a catch-all rule → Email Worker (see docs/cloudflare-email-worker.js) and set <code className="text-violet-300">CLOUDFLARE_WEBHOOK_SECRET</code>.</li>
            <li>Send a test email to a generated address and watch it arrive in the Inbox.</li>
          </ol>
        </CardContent>
      </Card>
    </div>
  );
}

function listToText(v: string[]) {
  return v.join("\n");
}
function textToList(v: string) {
  return v.split(/[\n,]/).map((s) => s.trim()).filter(Boolean);
}

function RetentionTab() {
  const qc = useQueryClient();
  const settings = useQuery({ queryKey: ["settings"], queryFn: systemApi.settings });
  const [form, setForm] = useState<Settings | null>(null);
  const [keywords, setKeywords] = useState("");
  const [trusted, setTrusted] = useState("");
  const [ignored, setIgnored] = useState("");

  useEffect(() => {
    if (settings.data) {
      const s = settings.data.settings;
      setForm(s);
      setKeywords(listToText(s.otp_keywords));
      setTrusted(listToText(s.otp_trusted_senders));
      setIgnored(listToText(s.otp_ignored_senders));
    }
  }, [settings.data]);

  const save = useMutation({
    mutationFn: () =>
      systemApi.updateSettings({
        ...form!,
        otp_keywords: textToList(keywords),
        otp_trusted_senders: textToList(trusted),
        otp_ignored_senders: textToList(ignored),
      }),
    onSuccess: (data) => {
      qc.setQueryData(["settings"], data);
      toast.success("Settings saved");
    },
    onError: (e: Error) => toast.error(e instanceof ApiError && e.details?.length ? `${e.details[0].field}: ${e.details[0].message}` : e.message),
  });

  if (!form) return <Skeleton className="h-96 w-full rounded-xl" />;
  const set = <K extends keyof Settings>(k: K, v: Settings[K]) => setForm({ ...form, [k]: v });

  return (
    <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }} className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2"><Clock className="size-4 text-violet-400" /> Message retention</CardTitle>
          <CardDescription>Messages are deleted automatically after this window. Mailboxes are never deleted by message expiry.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <div className="space-y-1.5">
            <Label htmlFor="retention">Keep messages for (minutes)</Label>
            <Input id="retention" type="number" min={1} max={1440} value={form.message_retention_minutes}
              onChange={(e) => set("message_retention_minutes", parseInt(e.target.value, 10) || 1)} />
            <p className="text-xs text-subtle">Default 10. Applies to newly received messages.</p>
          </div>
          <div className="flex items-center justify-between gap-4">
            <div>
              <Label htmlFor="block-images">Block remote images</Label>
              <p className="text-xs text-subtle">Prevents tracking pixels from reporting that you opened an email.</p>
            </div>
            <Switch id="block-images" checked={form.block_remote_images} onCheckedChange={(v) => set("block_remote_images", v)} />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2"><KeyRound className="size-4 text-violet-400" /> OTP detection</CardTitle>
          <CardDescription>Numbers are only treated as codes when the surrounding context matches these rules.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex items-center justify-between">
            <Label htmlFor="otp-enabled">Detect OTP codes</Label>
            <Switch id="otp-enabled" checked={form.otp_enabled} onCheckedChange={(v) => set("otp_enabled", v)} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="otp-min">Min digits</Label>
              <NativeSelect id="otp-min" value={form.otp_min_length} onChange={(e) => set("otp_min_length", Number(e.target.value))}>
                {[4, 5, 6, 7, 8].map((n) => <option key={n} value={n}>{n}</option>)}
              </NativeSelect>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="otp-max">Max digits</Label>
              <NativeSelect id="otp-max" value={form.otp_max_length} onChange={(e) => set("otp_max_length", Number(e.target.value))}>
                {[4, 5, 6, 7, 8].map((n) => <option key={n} value={n}>{n}</option>)}
              </NativeSelect>
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="keywords">Context keywords (one per line)</Label>
            <Textarea id="keywords" rows={4} value={keywords} onChange={(e) => setKeywords(e.target.value)} />
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="trusted">Trusted senders</Label>
              <Textarea id="trusted" rows={3} placeholder="accounts.google.com" value={trusted} onChange={(e) => setTrusted(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="ignored">Ignored senders</Label>
              <Textarea id="ignored" rows={3} placeholder="newsletter.example" value={ignored} onChange={(e) => setIgnored(e.target.value)} />
            </div>
          </div>
        </CardContent>
      </Card>

      <div className="lg:col-span-2 flex justify-end">
        <Button type="submit" loading={save.isPending}>Save settings</Button>
      </div>
    </form>
  );
}

function SecurityTab() {
  const { user } = useAuth();
  const health = useQuery({ queryKey: ["system-health"], queryFn: systemApi.health });
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const change = useMutation({
    mutationFn: () => authApi.changePassword(current, next),
    onSuccess: () => {
      toast.success("Password changed");
      setCurrent(""); setNext(""); setConfirm("");
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (next !== confirm) return toast.error("New passwords do not match.");
    change.mutate();
  };
  const sec = health.data?.security;

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>Change password</CardTitle>
          <CardDescription>Signed in as {user?.email}</CardDescription>
        </CardHeader>
        <CardContent>
          <form className="space-y-3" onSubmit={onSubmit}>
            <div className="space-y-1.5"><Label htmlFor="cur">Current password</Label><Input id="cur" type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} required /></div>
            <div className="space-y-1.5"><Label htmlFor="new">New password</Label><Input id="new" type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} required /></div>
            <div className="space-y-1.5"><Label htmlFor="conf">Confirm new password</Label><Input id="conf" type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} required /></div>
            <Button type="submit" loading={change.isPending} disabled={!current || !next}>Update password</Button>
          </form>
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>Security status</CardTitle></CardHeader>
        <CardContent className="divide-y divide-border">
          <StatusLine ok={sec?.secure_cookies} label="Secure (HTTPS-only) cookies" detail={sec?.secure_cookies ? "On" : "Off (dev)"} />
          <StatusLine ok={sec?.csrf_protection} label="CSRF protection" detail="Double-submit token" />
          <StatusLine ok={sec ? !sec.allow_unverified_domains : undefined} label="Domain verification enforced" detail={sec?.allow_unverified_domains ? "Disabled (dev)" : "On"} />
          <StatusLine ok={undefined} label="Rate limit" detail={sec?.rate_limit_default} />
          <StatusLine ok={undefined} label="Password hashing" detail="Argon2id" />
          <StatusLine ok={undefined} label="Allowed origins" detail={<span className="font-mono">{sec?.cors_origins.join(", ")}</span>} />
        </CardContent>
      </Card>
    </div>
  );
}

function SystemTab() {
  const health = useQuery({ queryKey: ["system-health"], queryFn: systemApi.health, refetchInterval: 30_000 });
  const h = health.data;
  const items: { icon: typeof Database; label: string; ok?: boolean; detail: ReactNode }[] = h
    ? [
        { icon: Database, label: "Database", ok: h.database.ok, detail: String(h.database.dialect ?? h.database.error ?? "") },
        { icon: Server, label: "Redis", ok: h.redis.ok, detail: h.redis.ok ? "Connected" : String(h.redis.error ?? "Unavailable") },
        { icon: RefreshCw, label: "Background workers", ok: h.workers.ok, detail: h.workers.mode ? String(h.workers.mode) : `${h.workers.workers ?? 0} online` },
        { icon: Mail, label: "Email provider", ok: h.email_provider.webhook_secret_configured, detail: h.email_provider.name },
        {
          icon: HardDrive,
          label: "Backups",
          ok: h.backup.configured ? !!h.backup.last_backup_at : undefined,
          detail: h.backup.configured
            ? h.backup.last_backup_at
              ? `${formatDateTime(h.backup.last_backup_at)} · ${formatBytes(h.backup.last_backup_size ?? 0)} · ${h.backup.count} file(s)`
              : "No backups yet"
            : "Not configured",
        },
      ]
    : [];
  return (
    <Card>
      <CardHeader className="flex-row items-center justify-between">
        <div>
          <CardTitle>System health</CardTitle>
          <CardDescription>Environment: {h?.environment ?? "…"} · Limit {h?.limits.max_mailboxes.toLocaleString()} mailboxes</CardDescription>
        </div>
        <Button size="sm" variant="secondary" onClick={() => health.refetch()} loading={health.isFetching}><RefreshCw /> Refresh</Button>
      </CardHeader>
      <CardContent>
        {health.isLoading ? (
          <Skeleton className="h-48 w-full" />
        ) : (
          <ul className="divide-y divide-border">
            {items.map(({ icon: Icon, label, ok, detail }) => (
              <li key={label} className="flex items-center gap-3 py-3">
                <div className={cn("flex size-8 items-center justify-center rounded-lg", ok === false ? "bg-destructive-soft text-red-400" : "bg-background/60 text-muted-foreground")}>
                  <Icon className="size-4" />
                </div>
                <span className="flex-1 text-sm">{label}</span>
                <span className="hidden max-w-[50%] truncate text-xs text-muted-foreground sm:block">{detail}</span>
                {ok === undefined ? <Badge variant="secondary">—</Badge> : ok ? <Badge variant="success">Healthy</Badge> : <Badge variant="destructive">Down</Badge>}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

const TABS = [
  { value: "domains", label: "Domains", icon: Globe },
  { value: "provider", label: "Email Provider", icon: Mail },
  { value: "retention", label: "Retention & OTP", icon: Clock },
  { value: "notifications", label: "Notifications", icon: Bell },
  { value: "security", label: "Security", icon: Shield },
  { value: "system", label: "System", icon: Server },
];

export function SettingsPage() {
  const [params, setParams] = useSearchParams();
  const tab = TABS.some((t) => t.value === params.get("tab")) ? params.get("tab")! : "domains";
  return (
    <div className="animate-fade-in">
      <PageHeader title="Settings" description="Domains, email provider, retention, security and system status." />
      <Tabs value={tab} onValueChange={(v) => setParams({ tab: v }, { replace: true })}>
        <TabsList className="max-sm:grid max-sm:h-auto max-sm:w-full max-sm:grid-cols-2">
          {TABS.map(({ value, label, icon: Icon }) => (
            <TabsTrigger key={value} value={value} className="max-sm:h-10"><Icon /> {label}</TabsTrigger>
          ))}
        </TabsList>
        <TabsContent value="domains"><DomainsTab /></TabsContent>
        <TabsContent value="provider"><ProviderTab /></TabsContent>
        <TabsContent value="retention"><RetentionTab /></TabsContent>
        <TabsContent value="notifications"><NotificationsTab /></TabsContent>
        <TabsContent value="security"><SecurityTab /></TabsContent>
        <TabsContent value="system"><SystemTab /></TabsContent>
      </Tabs>
    </div>
  );
}
