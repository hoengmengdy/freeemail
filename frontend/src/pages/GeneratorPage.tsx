import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Copy, Download, Globe, Inbox, Sparkles, Trash2, Wand2 } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { CopyButton } from "@/components/CopyButton";
import { EmptyState } from "@/components/EmptyState";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input, NativeSelect } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useCopy } from "@/hooks/useCopy";
import { cn, csvCell, downloadBlob } from "@/lib/utils";
import { domainsApi, mailboxesApi } from "@/services/api";
import type { Mailbox } from "@/types";

const PRESETS = [1, 10, 50, 100, 1000];

export function GeneratorPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { copy } = useCopy();
  const domains = useQuery({ queryKey: ["domains"], queryFn: domainsApi.list });

  const usable = useMemo(
    () => (domains.data?.items ?? []).filter((d) => d.status === "verified" || (domains.data?.allow_unverified && d.status !== "disabled")),
    [domains.data],
  );

  const [domainId, setDomainId] = useState("");
  const [mode, setMode] = useState<"random" | "custom">("random");
  const [count, setCount] = useState(10);
  const [style, setStyle] = useState<"readable" | "random">("readable");
  const [username, setUsername] = useState("");
  const [ttl, setTtl] = useState("");
  const [label, setLabel] = useState("");
  const [results, setResults] = useState<Mailbox[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [confirmDelete, setConfirmDelete] = useState(false);

  const effectiveDomain = domainId || usable[0]?.id || "";
  const domainName = usable.find((d) => d.id === effectiveDomain)?.domain_name ?? "";

  const generate = useMutation({
    mutationFn: async () => {
      const base = {
        domain_id: effectiveDomain,
        style,
        ttl_hours: ttl ? Number(ttl) : null,
        label: label.trim() || null,
      };
      if (mode === "custom") return [(await mailboxesApi.create({ ...base, username: username.trim() })).mailbox];
      if (count === 1) return [(await mailboxesApi.create(base)).mailbox];
      return (await mailboxesApi.bulk({ ...base, count })).items;
    },
    onSuccess: (items) => {
      setResults(items);
      setSelected(new Set());
      setUsername("");
      toast.success(`${items.length.toLocaleString()} address${items.length === 1 ? "" : "es"} created`);
      qc.invalidateQueries({ queryKey: ["mailboxes"] });
      qc.invalidateQueries({ queryKey: ["stats"] });
      qc.invalidateQueries({ queryKey: ["activity"] });
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const bulkDelete = useMutation({
    mutationFn: (ids: string[]) => mailboxesApi.bulkDelete(ids),
    onSuccess: (res, ids) => {
      setResults((r) => r.filter((m) => !ids.includes(m.id)));
      setSelected(new Set());
      toast.success(`${res.deleted} address(es) deleted`);
      qc.invalidateQueries({ queryKey: ["mailboxes"] });
      qc.invalidateQueries({ queryKey: ["stats"] });
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const allSelected = results.length > 0 && selected.size === results.length;
  const toggleAll = () => setSelected(allSelected ? new Set() : new Set(results.map((m) => m.id)));
  const toggle = (id: string) =>
    setSelected((s) => {
      const next = new Set(s);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const exportResults = () => {
    const rows = [["email_address", "status", "label", "created_at", "expires_at"]];
    results.forEach((m) => rows.push([m.email_address, m.status, m.label ?? "", m.created_at, m.expires_at ?? ""]));
    downloadBlob(new Blob([rows.map((r) => r.map(csvCell).join(",")).join("\n")], { type: "text/csv" }), "generated-addresses.csv");
  };

  const countValid = Number.isInteger(count) && count >= 1 && count <= 1000;
  const canSubmit = !!effectiveDomain && (mode === "custom" ? username.trim().length > 0 : countValid);

  if (!domains.isLoading && usable.length === 0) {
    return (
      <div className="animate-fade-in">
        <PageHeader title="Email Generator" description="Create addresses on domains you own." />
        <Card>
          <EmptyState
            icon={Globe}
            title="Add and verify a domain first"
            description="Addresses can only be generated on a custom domain you own, after its DNS records are verified."
            action={
              <Button asChild>
                <Link to="/settings?tab=domains">
                  <Globe /> Set up a domain
                </Link>
              </Button>
            }
          />
        </Card>
      </div>
    );
  }

  return (
    <div className="animate-fade-in">
      <PageHeader title="Email Generator" description="Create up to 1,000 addresses at once on your own domain." />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-5">
        <Card className="lg:col-span-2 h-fit">
          <CardHeader>
            <CardTitle>New addresses</CardTitle>
            <CardDescription>Every address is checked for uniqueness.</CardDescription>
          </CardHeader>
          <CardContent>
            <form
              className="space-y-5"
              onSubmit={(e) => {
                e.preventDefault();
                if (canSubmit) generate.mutate();
              }}
            >
              <div className="space-y-1.5">
                <Label htmlFor="domain">Domain</Label>
                <NativeSelect id="domain" value={effectiveDomain} onChange={(e) => setDomainId(e.target.value)}>
                  {usable.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.domain_name}
                      {d.status !== "verified" ? " (unverified – dev mode)" : ""}
                    </option>
                  ))}
                </NativeSelect>
              </div>

              <Tabs value={mode} onValueChange={(v) => setMode(v as "random" | "custom")}>
                <TabsList className="w-full">
                  <TabsTrigger value="random" className="flex-1"><Wand2 /> Random</TabsTrigger>
                  <TabsTrigger value="custom" className="flex-1"><Sparkles /> Custom username</TabsTrigger>
                </TabsList>

                <TabsContent value="random" className="space-y-4">
                  <div className="space-y-1.5">
                    <Label>How many?</Label>
                    <div className="grid grid-cols-5 gap-1.5">
                      {PRESETS.map((n) => (
                        <button
                          type="button"
                          key={n}
                          onClick={() => setCount(n)}
                          className={cn(
                            "h-9 max-sm:h-11 rounded-md border text-sm font-medium tabular transition-colors cursor-pointer",
                            count === n
                              ? "border-primary bg-primary-soft text-foreground"
                              : "border-border bg-background/40 text-muted-foreground hover:text-foreground hover:border-border-strong",
                          )}
                        >
                          {n.toLocaleString()}
                        </button>
                      ))}
                    </div>
                    <Input
                      type="number"
                      min={1}
                      max={1000}
                      aria-label="Custom count"
                      value={Number.isNaN(count) ? "" : count}
                      onChange={(e) => setCount(parseInt(e.target.value, 10))}
                      className="mt-2"
                    />
                    {!countValid && <p className="text-xs text-red-400">Enter a number from 1 to 1,000.</p>}
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="style">Username style</Label>
                    <NativeSelect id="style" value={style} onChange={(e) => setStyle(e.target.value as "readable" | "random")}>
                      <option value="readable">Readable (swift.falcon4821)</option>
                      <option value="random">Random (k3x9q2m7v1ab)</option>
                    </NativeSelect>
                  </div>
                </TabsContent>

                <TabsContent value="custom" className="space-y-1.5">
                  <Label htmlFor="username">Username</Label>
                  <div className="flex items-center rounded-md border border-input bg-background/60 focus-within:border-primary focus-within:ring-2 focus-within:ring-ring">
                    <input
                      id="username"
                      value={username}
                      onChange={(e) => setUsername(e.target.value.toLowerCase())}
                      placeholder="newsletter"
                      maxLength={64}
                      autoComplete="off"
                      className="h-9 max-sm:h-11 min-w-0 flex-1 bg-transparent px-3 text-base sm:text-sm outline-none placeholder:text-subtle"
                    />
                    <span className="min-w-0 max-w-[55%] truncate pr-3 text-sm text-subtle">@{domainName}</span>
                  </div>
                  <p className="text-xs text-subtle">Letters, digits, dot, dash and underscore.</p>
                </TabsContent>
              </Tabs>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <Label htmlFor="ttl">Mailbox expiry</Label>
                  <NativeSelect id="ttl" value={ttl} onChange={(e) => setTtl(e.target.value)}>
                    <option value="">Never</option>
                    <option value="1">1 hour</option>
                    <option value="24">24 hours</option>
                    <option value="168">7 days</option>
                    <option value="720">30 days</option>
                  </NativeSelect>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="label">Label (optional)</Label>
                  <Input id="label" value={label} onChange={(e) => setLabel(e.target.value)} maxLength={120} placeholder="e.g. signups" />
                </div>
              </div>
              <p className="text-xs text-subtle">
                Mailbox expiry is separate from message retention — messages always auto-delete after the retention window.
              </p>

              <Button type="submit" className="w-full" loading={generate.isPending} disabled={!canSubmit}>
                <Sparkles />
                {mode === "custom" ? "Create address" : `Generate ${countValid ? count.toLocaleString() : ""} address${count === 1 ? "" : "es"}`}
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card className="lg:col-span-3 flex flex-col">
          <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Generated</CardTitle>
              <CardDescription>{results.length ? `${results.length.toLocaleString()} new address(es)` : "Results appear here"}</CardDescription>
            </div>
            {results.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                <Button size="sm" variant="secondary" onClick={() => copy(results.map((m) => m.email_address).join("\n"), `${results.length} addresses copied`)}>
                  <Copy /> Copy all
                </Button>
                <Button size="sm" variant="secondary" onClick={exportResults}>
                  <Download /> CSV
                </Button>
                <Button size="sm" variant="destructive-ghost" disabled={selected.size === 0} onClick={() => setConfirmDelete(true)}>
                  <Trash2 /> Delete{selected.size ? ` (${selected.size})` : ""}
                </Button>
              </div>
            )}
          </CardHeader>
          <CardContent className="flex-1 p-0">
            {results.length === 0 ? (
              <EmptyState icon={Sparkles} title="Nothing generated yet" description="Pick a count and press Generate." />
            ) : (
              <>
                <div className="flex items-center gap-3 border-y border-border bg-background/40 px-5 py-2 text-xs text-muted-foreground">
                  <Checkbox checked={allSelected ? true : selected.size ? "indeterminate" : false} onCheckedChange={toggleAll} aria-label="Select all" />
                  Select all
                </div>
                <ul className="max-h-[520px] divide-y divide-border overflow-y-auto scrollbar-thin">
                  {results.map((m) => (
                    <li key={m.id} className="flex items-center gap-3 px-5 py-2 hover:bg-card-hover">
                      <Checkbox checked={selected.has(m.id)} onCheckedChange={() => toggle(m.id)} aria-label={`Select ${m.email_address}`} />
                      <span className="min-w-0 flex-1 break-all font-mono text-sm">{m.email_address}</span>
                      <Button variant="ghost" size="icon-sm" aria-label="Open inbox" title="Open inbox" onClick={() => navigate(`/inbox?mailbox=${m.id}`)}>
                        <Inbox />
                      </Button>
                      <CopyButton value={m.email_address} toastLabel="Address copied" />
                    </li>
                  ))}
                </ul>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      {domains.data && !domains.data.items.some((d) => d.status === "verified") && domains.data.allow_unverified && (
        <p className="mt-4 flex items-center gap-2 text-xs text-amber-400">
          <AlertTriangle className="size-3.5" /> Development mode: unverified domains are allowed. Mail will not arrive until DNS is configured.
        </p>
      )}

      <ConfirmDialog
        open={confirmDelete}
        onOpenChange={setConfirmDelete}
        title={`Delete ${selected.size} address(es)?`}
        description="The addresses and any messages they hold are removed permanently."
        onConfirm={() => bulkDelete.mutateAsync([...selected])}
      />
    </div>
  );
}
