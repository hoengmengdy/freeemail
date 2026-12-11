import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCheck,
  ImageOff,
  Inbox,
  KeyRound,
  Mail,
  MailOpen,
  Paperclip,
  Search,
  ShieldAlert,
  Trash2,
  X,
} from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Countdown } from "@/components/Countdown";
import { CopyButton } from "@/components/CopyButton";
import { EmailViewer } from "@/components/EmailViewer";
import { EmptyState } from "@/components/EmptyState";
import { ErrorState } from "@/components/ErrorState";
import { NotificationBanner } from "@/components/Notifications";
import { Pagination } from "@/components/Pagination";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useDebounce } from "@/hooks/useDebounce";
import { useNow } from "@/hooks/useNow";
import { cn, formatBytes, formatDateTime, initials, timeAgo } from "@/lib/utils";
import { mailboxesApi, messagesApi, type MessageQuery } from "@/services/api";

type Filter = "all" | "unread" | "read" | "otp";

function MessageDetailPane({ id, onBack }: { id: string; onBack: () => void }) {
  const qc = useQueryClient();
  const { data, isLoading, isError, error } = useQuery({ queryKey: ["messages", "detail", id], queryFn: () => messagesApi.get(id) });
  const message = data?.message;

  const setRead = useMutation({
    mutationFn: (isRead: boolean) => messagesApi.setRead(id, isRead),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["messages"] });
      qc.invalidateQueries({ queryKey: ["stats"] });
    },
  });
  const remove = useMutation({
    mutationFn: () => messagesApi.remove(id),
    onSuccess: () => {
      toast.success("Message deleted");
      qc.invalidateQueries({ queryKey: ["messages"] });
      qc.invalidateQueries({ queryKey: ["otp"] });
      qc.invalidateQueries({ queryKey: ["stats"] });
      onBack();
    },
    onError: (e: Error) => toast.error(e.message),
  });

  // Opening a message marks it read.
  useEffect(() => {
    if (message && !message.is_read && !setRead.isPending) setRead.mutate(true);
  }, [message?.id]);

  if (isLoading) {
    return (
      <div className="space-y-3 p-5">
        <Skeleton className="h-6 w-2/3" />
        <Skeleton className="h-4 w-1/2" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }
  if (isError || !message) {
    return (
      <div className="p-5">
        <Button variant="ghost" size="sm" onClick={onBack} className="lg:hidden"><ArrowLeft /> Back</Button>
        <ErrorState error={error ?? new Error("Message not found or expired.")} />
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col animate-fade-in">
      <div className="flex items-center gap-1 border-b border-border px-3 py-2">
        <Button variant="ghost" size="icon-sm" onClick={onBack} aria-label="Back to list" className="lg:hidden"><ArrowLeft /></Button>
        <div className="flex-1" />
        <Countdown to={message.expires_at} className="mr-2" />
        <Button variant="ghost" size="icon-sm" title="Mark as unread" aria-label="Mark as unread" onClick={() => setRead.mutate(false)}><Mail /></Button>
        <Button variant="destructive-ghost" size="icon-sm" title="Delete" aria-label="Delete message" onClick={() => remove.mutate()} disabled={remove.isPending}><Trash2 /></Button>
        <Button variant="ghost" size="icon-sm" onClick={onBack} aria-label="Close" className="hidden lg:inline-flex"><X /></Button>
      </div>

      <div className="flex-1 overflow-y-auto p-4 scrollbar-thin sm:p-5">
        <h2 className="text-lg font-semibold leading-snug break-words">{message.subject || "(no subject)"}</h2>
        <div className="mt-4 flex items-start gap-3">
          <div className="flex size-9 shrink-0 items-center justify-center rounded-full bg-primary-soft text-xs font-semibold text-violet-300">
            {initials(message.sender_name || message.sender)}
          </div>
          <div className="min-w-0 flex-1 text-sm">
            <p className="truncate">
              <span className="font-medium">{message.sender_name || message.sender}</span>
              {message.sender_name && <span className="text-muted-foreground"> &lt;{message.sender}&gt;</span>}
            </p>
            <p className="break-all text-muted-foreground">
              to <span className="font-mono text-xs">{message.recipient}</span>
            </p>
            <p className="mt-0.5 text-xs text-subtle sm:hidden">{formatDateTime(message.received_at)}</p>
          </div>
          <span className="hidden shrink-0 text-xs text-subtle sm:block">{formatDateTime(message.received_at)}</span>
        </div>

        {message.otp_codes.length > 0 && (
          <div className="mt-5 flex flex-wrap items-center gap-3 rounded-lg border border-primary/30 bg-primary-soft px-4 py-3">
            <KeyRound className="size-4 text-violet-300" />
            <span className="text-sm text-muted-foreground">Detected code</span>
            {message.otp_codes.map((o) => (
              <div key={o.id} className="flex items-center gap-1">
                <span className="font-mono text-xl font-semibold tracking-[0.2em]">{o.code}</span>
                <CopyButton value={o.code} toastLabel="OTP copied" />
              </div>
            ))}
          </div>
        )}

        {message.blocked_remote_images > 0 && (
          <p className="mt-4 flex items-center gap-2 text-xs text-muted-foreground">
            <ImageOff className="size-3.5" /> {message.blocked_remote_images} remote image(s) blocked to prevent tracking.
          </p>
        )}

        <Tabs defaultValue={message.sanitized_body_html ? "html" : "text"} className="mt-4">
          <TabsList>
            <TabsTrigger value="html" disabled={!message.sanitized_body_html}>HTML</TabsTrigger>
            <TabsTrigger value="text">Plain text</TabsTrigger>
          </TabsList>
          <TabsContent value="html">
            {message.sanitized_body_html && <EmailViewer html={message.sanitized_body_html} title={message.subject} />}
          </TabsContent>
          <TabsContent value="text">
            <pre className="whitespace-pre-wrap break-words rounded-lg border border-border bg-background/50 p-4 font-sans text-sm leading-relaxed text-foreground/90">
              {message.body_text || "(empty message)"}
            </pre>
          </TabsContent>
        </Tabs>

        {message.attachments.length > 0 && (
          <div className="mt-5">
            <p className="mb-2 flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
              <Paperclip className="size-3.5" /> {message.attachments.length} attachment(s) · metadata only, files are not stored
            </p>
            <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {message.attachments.map((a) => (
                <li key={a.id} className={cn("flex items-center gap-3 rounded-lg border px-3 py-2", a.is_unsafe ? "border-destructive/40 bg-destructive-soft" : "border-border bg-background/40")}>
                  {a.is_unsafe ? <ShieldAlert className="size-4 shrink-0 text-red-400" /> : <Paperclip className="size-4 shrink-0 text-muted-foreground" />}
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm">{a.filename}</p>
                    <p className="truncate text-xs text-subtle">{a.content_type} · {formatBytes(a.size_bytes)}</p>
                  </div>
                  {a.is_unsafe && <Badge variant="destructive">Unsafe type</Badge>}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  );
}

export function InboxPage() {
  const { messageId } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const mailboxId = params.get("mailbox") ?? "";
  const now = useNow(15_000);

  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  const [page, setPage] = useState(1);
  const q = useDebounce(search, 300);

  const query: MessageQuery = {
    page,
    per_page: 30,
    q,
    mailbox_id: mailboxId,
    status: filter === "unread" || filter === "read" ? filter : "",
    has_otp: filter === "otp" ? true : undefined,
  };
  const list = useQuery({ queryKey: ["messages", "list", query], queryFn: () => messagesApi.list(query), placeholderData: keepPreviousData, refetchInterval: 30_000 });
  const mailbox = useQuery({ queryKey: ["mailboxes", "one", mailboxId], queryFn: () => mailboxesApi.get(mailboxId), enabled: !!mailboxId });

  const markAll = useMutation({
    mutationFn: messagesApi.markAllRead,
    onSuccess: (r) => {
      toast.success(`${r.updated} marked as read`);
      qc.invalidateQueries({ queryKey: ["messages"] });
      qc.invalidateQueries({ queryKey: ["stats"] });
    },
  });

  const items = list.data?.items ?? [];
  const open = (id: string) => navigate(`/inbox/${id}${mailboxId ? `?mailbox=${mailboxId}` : ""}`);
  const back = () => navigate(`/inbox${mailboxId ? `?mailbox=${mailboxId}` : ""}`);

  return (
    <div className="animate-fade-in">
      <div className={cn("mb-3 flex items-center justify-between gap-3 sm:mb-4", messageId && "max-lg:hidden")}>
        <div>
          <h1 className="text-xl font-semibold tracking-tight sm:text-2xl">Inbox</h1>
          <p className="mt-1 hidden text-sm text-muted-foreground sm:block">Real incoming mail, updated live. Messages auto-delete after the retention window.</p>
        </div>
        <Button variant="secondary" size="sm" onClick={() => markAll.mutate()} loading={markAll.isPending}>
          <CheckCheck /> Mark all read
        </Button>
      </div>

      {!messageId && <NotificationBanner />}

      <Card className="grid grid-cols-1 overflow-hidden lg:h-[calc(100dvh-11rem)] lg:grid-cols-[minmax(320px,400px)_minmax(0,1fr)]">
        <div className={cn("flex min-h-0 min-w-0 flex-col border-border lg:border-r", messageId && "hidden lg:flex")}>
          <div className="space-y-2 border-b border-border p-3">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-subtle" />
              <Input className="pl-9" placeholder="Search sender, subject, recipient…" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} aria-label="Search messages" />
            </div>
            <div className="flex items-center gap-1 overflow-x-auto scrollbar-thin">
              {(["all", "unread", "read", "otp"] as Filter[]).map((f) => (
                <button
                  key={f}
                  onClick={() => { setFilter(f); setPage(1); }}
                  className={cn("h-7 max-sm:h-9 max-sm:px-3 shrink-0 rounded-md px-2.5 text-xs font-medium capitalize transition-colors cursor-pointer", filter === f ? "bg-elevated text-foreground" : "text-muted-foreground hover:text-foreground")}
                >
                  {f === "otp" ? "With OTP" : f}
                </button>
              ))}
            </div>
            {mailboxId && (
              <div className="flex items-center gap-2 rounded-md border border-primary/30 bg-primary-soft px-2.5 py-1.5 text-xs">
                <Inbox className="size-3.5 text-violet-300" />
                <span className="min-w-0 flex-1 truncate font-mono">{mailbox.data?.mailbox.email_address ?? "Loading…"}</span>
                {mailbox.data && <CopyButton value={mailbox.data.mailbox.email_address} className="size-6" toastLabel="Address copied" />}
                <button className="cursor-pointer text-muted-foreground hover:text-foreground" aria-label="Clear mailbox filter" onClick={() => { params.delete("mailbox"); setParams(params); setPage(1); }}>
                  <X className="size-3.5" />
                </button>
              </div>
            )}
          </div>

          <div className="min-h-0 flex-1 overflow-y-auto scrollbar-thin">
            {list.isError ? (
              <ErrorState error={list.error} onRetry={() => list.refetch()} />
            ) : list.isLoading ? (
              <div className="space-y-2 p-3">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-16 w-full" />)}</div>
            ) : items.length === 0 ? (
              <EmptyState
                icon={MailOpen}
                title={q || filter !== "all" ? "No matching messages" : "Inbox is empty"}
                description={mailboxId ? "Send an email to this address and it will appear here instantly." : "New mail appears here instantly when it arrives."}
              />
            ) : (
              <ul className="divide-y divide-border">
                {items.map((m) => (
                  <li key={m.id}>
                    <button
                      onClick={() => open(m.id)}
                      className={cn(
                        "flex w-full gap-3 px-4 py-3 text-left transition-colors cursor-pointer hover:bg-card-hover",
                        messageId === m.id && "bg-primary-soft hover:bg-primary-soft",
                      )}
                    >
                      <span className={cn("mt-1.5 size-2 shrink-0 rounded-full", m.is_read ? "bg-transparent" : "bg-primary")} />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-baseline justify-between gap-2">
                          <p className={cn("truncate text-sm", !m.is_read && "font-semibold")}>{m.sender_name || m.sender}</p>
                          <span className="shrink-0 text-[11px] text-subtle">{timeAgo(m.received_at, now)}</span>
                        </div>
                        <p className={cn("truncate text-sm", m.is_read ? "text-muted-foreground" : "text-foreground")}>{m.subject || "(no subject)"}</p>
                        <p className="truncate text-xs text-subtle">{m.preview}</p>
                        <div className="mt-1.5 flex items-center gap-1.5">
                          {m.otp && <Badge className="shrink-0 font-mono"><KeyRound /> {m.otp}</Badge>}
                          {m.attachment_count > 0 && <Badge variant="secondary"><Paperclip /> {m.attachment_count}</Badge>}
                          {!mailboxId && <span className="min-w-0 flex-1 truncate font-mono text-[11px] text-subtle">{m.recipient}</span>}
                          <Countdown to={m.expires_at} compact className="ml-auto shrink-0 text-[11px]" />
                        </div>
                      </div>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
          <Pagination pagination={list.data?.pagination} onPage={setPage} />
        </div>

        <div className={cn("min-h-[60vh] min-w-0 lg:min-h-0", !messageId && "hidden lg:block")}>
          {messageId ? (
            <MessageDetailPane key={messageId} id={messageId} onBack={back} />
          ) : (
            <div className="flex h-full items-center justify-center">
              <EmptyState icon={Mail} title="Select a message" description="Choose an email from the list to read it." />
            </div>
          )}
        </div>
      </Card>

      <p className="mt-3 hidden items-center gap-1.5 text-xs text-subtle sm:flex">
        <AlertTriangle className="size-3" /> HTML is sanitized and rendered in an isolated sandbox. Scripts and remote content are blocked.
      </p>
    </div>
  );
}
