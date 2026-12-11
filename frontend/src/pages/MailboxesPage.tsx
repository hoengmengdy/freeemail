import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Inbox, Mail, Pause, Play, Search, Sparkles, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { CopyButton } from "@/components/CopyButton";
import { EmptyState } from "@/components/EmptyState";
import { ErrorState } from "@/components/ErrorState";
import { PageHeader } from "@/components/PageHeader";
import { Pagination } from "@/components/Pagination";
import { StatusBadge } from "@/components/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input, NativeSelect } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useDebounce } from "@/hooks/useDebounce";
import { downloadBlob, formatDateTime } from "@/lib/utils";
import { domainsApi, mailboxesApi, type MailboxQuery } from "@/services/api";
import type { Mailbox } from "@/types";

export function MailboxesPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [domainId, setDomainId] = useState("");
  const [sort, setSort] = useState("newest");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [pendingDelete, setPendingDelete] = useState<Mailbox[] | null>(null);
  const q = useDebounce(search, 300);

  const query: MailboxQuery = { page, per_page: 25, q, status, domain_id: domainId, sort };
  const list = useQuery({
    queryKey: ["mailboxes", query],
    queryFn: () => mailboxesApi.list(query),
    placeholderData: keepPreviousData,
  });
  const domains = useQuery({ queryKey: ["domains"], queryFn: domainsApi.list });

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ["mailboxes"] });
    qc.invalidateQueries({ queryKey: ["stats"] });
  };

  const toggleStatus = useMutation({
    mutationFn: (m: Mailbox) => mailboxesApi.update(m.id, { status: m.status === "active" ? "disabled" : "active" }),
    onSuccess: ({ mailbox }) => {
      toast.success(`${mailbox.email_address} ${mailbox.status === "active" ? "enabled" : "disabled"}`);
      invalidate();
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const remove = async (items: Mailbox[]) => {
    try {
      if (items.length === 1) await mailboxesApi.remove(items[0].id);
      else await mailboxesApi.bulkDelete(items.map((m) => m.id));
      toast.success(`${items.length} mailbox(es) deleted`);
      setSelected(new Set());
      invalidate();
    } catch (e) {
      toast.error((e as Error).message);
      throw e;
    }
  };

  const exportCsv = async () => {
    try {
      const blob = await mailboxesApi.exportCsv({ q, status, domain_id: domainId, sort });
      downloadBlob(blob, "mailboxes.csv");
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  const items = list.data?.items ?? [];
  const allSelected = items.length > 0 && items.every((m) => selected.has(m.id));
  const toggleAll = () =>
    setSelected((s) => {
      const next = new Set(s);
      items.forEach((m) => (allSelected ? next.delete(m.id) : next.add(m.id)));
      return next;
    });
  const toggle = (id: string) =>
    setSelected((s) => {
      const next = new Set(s);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  const selectedItems = items.filter((m) => selected.has(m.id));
  const resetPage = <T,>(fn: (v: T) => void) => (v: T) => {
    fn(v);
    setPage(1);
  };

  return (
    <div className="animate-fade-in">
      <PageHeader
        title="Mailboxes"
        description={list.data ? `${list.data.pagination.total.toLocaleString()} address(es)` : "Manage your addresses"}
        actions={
          <>
            <Button variant="secondary" onClick={exportCsv}>
              <Download /> Export CSV
            </Button>
            <Button asChild>
              <Link to="/generator">
                <Sparkles /> Generate
              </Link>
            </Button>
          </>
        }
      />

      <Card>
        <div className="flex flex-col gap-2 border-b border-border p-3 sm:flex-row sm:items-center">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-subtle" />
            <Input className="pl-9" placeholder="Search address or label…" value={search} onChange={(e) => resetPage(setSearch)(e.target.value)} aria-label="Search mailboxes" />
          </div>
          <div className="grid grid-cols-2 gap-2 sm:flex">
            <NativeSelect aria-label="Status filter" value={status} onChange={(e) => resetPage(setStatus)(e.target.value)} className="sm:w-32">
              <option value="">All status</option>
              <option value="active">Active</option>
              <option value="disabled">Disabled</option>
              <option value="expired">Expired</option>
            </NativeSelect>
            <NativeSelect aria-label="Domain filter" value={domainId} onChange={(e) => resetPage(setDomainId)(e.target.value)} className="max-sm:order-last max-sm:col-span-2 sm:w-40">
              <option value="">All domains</option>
              {domains.data?.items.map((d) => <option key={d.id} value={d.id}>{d.domain_name}</option>)}
            </NativeSelect>
            <NativeSelect aria-label="Sort" value={sort} onChange={(e) => resetPage(setSort)(e.target.value)} className="sm:w-36">
              <option value="newest">Newest</option>
              <option value="oldest">Oldest</option>
              <option value="activity">Last activity</option>
              <option value="received">Most received</option>
              <option value="address">A → Z</option>
            </NativeSelect>
          </div>
        </div>

        {selected.size > 0 && (
          <div className="flex items-center justify-between gap-2 border-b border-border bg-primary-soft px-4 py-2 text-sm animate-fade-in">
            <span>{selected.size} selected</span>
            <div className="flex gap-1">
              <Button size="sm" variant="ghost" onClick={() => setSelected(new Set())}>Clear</Button>
              <Button size="sm" variant="destructive" onClick={() => setPendingDelete(selectedItems)} disabled={!selectedItems.length}>
                <Trash2 /> Delete
              </Button>
            </div>
          </div>
        )}

        {list.isError ? (
          <ErrorState error={list.error} onRetry={() => list.refetch()} />
        ) : list.isLoading ? (
          <div className="space-y-2 p-4">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-11 w-full" />)}</div>
        ) : items.length === 0 ? (
          <EmptyState
            icon={Mail}
            title={q || status || domainId ? "No matching mailboxes" : "No mailboxes yet"}
            description={q || status || domainId ? "Try another search or filter." : "Generate your first addresses to start receiving mail."}
            action={!q && !status && !domainId ? <Button asChild><Link to="/generator"><Sparkles /> Generate</Link></Button> : undefined}
          />
        ) : (
          <>
            {/* Desktop table */}
            <div className="hidden overflow-x-auto md:block">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border text-left text-xs text-muted-foreground">
                    <th className="w-10 px-4 py-2.5"><Checkbox checked={allSelected} onCheckedChange={toggleAll} aria-label="Select page" /></th>
                    <th className="px-2 py-2.5 font-medium">Email address</th>
                    <th className="px-2 py-2.5 font-medium">Status</th>
                    <th className="px-2 py-2.5 font-medium">Created</th>
                    <th className="px-2 py-2.5 font-medium">Expires</th>
                    <th className="px-2 py-2.5 text-right font-medium">Messages</th>
                    <th className="px-4 py-2.5 text-right font-medium">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {items.map((m) => (
                    <tr key={m.id} className="group hover:bg-card-hover">
                      <td className="px-4 py-2"><Checkbox checked={selected.has(m.id)} onCheckedChange={() => toggle(m.id)} aria-label={`Select ${m.email_address}`} /></td>
                      <td className="max-w-xs px-2 py-2">
                        <p className="truncate font-mono text-[13px]">{m.email_address}</p>
                        {m.label && <p className="truncate text-xs text-subtle">{m.label}</p>}
                      </td>
                      <td className="px-2 py-2"><StatusBadge status={m.status} /></td>
                      <td className="whitespace-nowrap px-2 py-2 text-muted-foreground">{formatDateTime(m.created_at)}</td>
                      <td className="whitespace-nowrap px-2 py-2 text-muted-foreground">{m.expires_at ? formatDateTime(m.expires_at) : "Never"}</td>
                      <td className="px-2 py-2 text-right tabular">
                        <span className="text-foreground">{m.message_count ?? 0}</span>
                        <span className="text-subtle"> / {m.received_count}</span>
                      </td>
                      <td className="px-4 py-2">
                        <div className="flex justify-end gap-0.5">
                          <Button variant="ghost" size="icon-sm" title="Open inbox" aria-label="Open inbox" onClick={() => navigate(`/inbox?mailbox=${m.id}`)}><Inbox /></Button>
                          <CopyButton value={m.email_address} toastLabel="Address copied" />
                          {m.status !== "expired" && (
                            <Button variant="ghost" size="icon-sm" title={m.status === "active" ? "Disable" : "Enable"} aria-label={m.status === "active" ? "Disable" : "Enable"} onClick={() => toggleStatus.mutate(m)}>
                              {m.status === "active" ? <Pause /> : <Play />}
                            </Button>
                          )}
                          <Button variant="destructive-ghost" size="icon-sm" title="Delete" aria-label="Delete" onClick={() => setPendingDelete([m])}><Trash2 /></Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Mobile cards */}
            <ul className="divide-y divide-border md:hidden">
              {items.map((m) => (
                <li key={m.id} className="flex items-start gap-3 p-4">
                  <Checkbox className="mt-1" checked={selected.has(m.id)} onCheckedChange={() => toggle(m.id)} aria-label={`Select ${m.email_address}`} />
                  <div className="min-w-0 flex-1">
                    <p className="break-all font-mono text-sm">{m.email_address}</p>
                    {m.label && <p className="truncate text-xs text-subtle">{m.label}</p>}
                    <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                      <StatusBadge status={m.status} />
                      <span>{m.message_count ?? 0} msg · {m.received_count} total</span>
                    </div>
                    <div className="mt-2 flex gap-1">
                      <Button size="sm" variant="secondary" onClick={() => navigate(`/inbox?mailbox=${m.id}`)}><Inbox /> Inbox</Button>
                      <CopyButton value={m.email_address} label="Copy" toastLabel="Address copied" />
                      {m.status !== "expired" && (
                        <Button variant="ghost" size="icon-sm" aria-label={m.status === "active" ? "Disable" : "Enable"} onClick={() => toggleStatus.mutate(m)}>
                          {m.status === "active" ? <Pause /> : <Play />}
                        </Button>
                      )}
                      <Button size="icon-sm" variant="destructive-ghost" aria-label="Delete" onClick={() => setPendingDelete([m])}><Trash2 /></Button>
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          </>
        )}
        <Pagination pagination={list.data?.pagination} onPage={setPage} />
      </Card>

      <ConfirmDialog
        open={!!pendingDelete}
        onOpenChange={(o) => !o && setPendingDelete(null)}
        title={pendingDelete?.length === 1 ? "Delete this mailbox?" : `Delete ${pendingDelete?.length} mailboxes?`}
        description={
          pendingDelete?.length === 1
            ? `${pendingDelete[0].email_address} and its messages will be removed. Mail sent to it afterwards is rejected.`
            : "These addresses and their messages will be removed permanently."
        }
        onConfirm={() => (pendingDelete ? remove(pendingDelete) : undefined)}
      />
    </div>
  );
}
