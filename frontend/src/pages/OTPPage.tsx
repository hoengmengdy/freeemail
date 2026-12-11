import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ArrowUpRight, Check, Copy, KeyRound, Search } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Countdown } from "@/components/Countdown";
import { EmptyState } from "@/components/EmptyState";
import { ErrorState } from "@/components/ErrorState";
import { PageHeader } from "@/components/PageHeader";
import { Pagination } from "@/components/Pagination";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useCopy } from "@/hooks/useCopy";
import { useDebounce } from "@/hooks/useDebounce";
import { useNow } from "@/hooks/useNow";
import { timeAgo } from "@/lib/utils";
import { otpApi } from "@/services/api";
import type { OTPCode } from "@/types";

export function OTPCard({ otp, now }: { otp: OTPCode; now: number }) {
  const { copy, copied } = useCopy();
  const done = copied === otp.code;
  return (
    <Card className="flex min-w-0 flex-col p-4 transition-colors hover:border-border-strong">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate text-sm font-medium">{otp.sender_name || otp.sender}</p>
          <p className="truncate text-xs text-muted-foreground" title={otp.subject}>{otp.subject || "(no subject)"}</p>
        </div>
        <span className="shrink-0 text-xs text-subtle">{timeAgo(otp.detected_at, now)}</span>
      </div>

      <button
        onClick={() => copy(otp.code, "OTP copied")}
        className="group mt-4 flex items-center justify-between gap-3 rounded-lg border border-border bg-background/60 px-4 py-3 max-sm:min-h-16 text-left transition-colors hover:border-primary/50 cursor-pointer"
        aria-label={`Copy code ${otp.code}`}
      >
        <span className="font-mono text-2xl font-semibold tracking-[0.25em] tabular">{otp.code}</span>
        <span className="flex items-center gap-1 text-xs text-muted-foreground group-hover:text-foreground">
          {done ? <Check className="size-4 text-success" /> : <Copy className="size-4" />}
          {done ? "Copied" : "Copy"}
        </span>
      </button>

      <div className="mt-3 flex items-center justify-between gap-2 text-xs">
        <span className="min-w-0 truncate font-mono text-subtle" title={otp.recipient}>{otp.recipient}</span>
        {otp.expires_at && <Countdown to={otp.expires_at} compact />}
      </div>
      <Button variant="ghost" size="sm" className="mt-2 self-start px-2" asChild>
        <Link to={`/inbox/${otp.message_id}`}>
          Open email <ArrowUpRight />
        </Link>
      </Button>
    </Card>
  );
}

export function OTPPage() {
  const now = useNow(15_000);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const q = useDebounce(search, 300);
  const list = useQuery({
    queryKey: ["otp", { q, page }],
    queryFn: () => otpApi.list({ q, page, per_page: 24 }),
    placeholderData: keepPreviousData,
    refetchInterval: 30_000,
  });
  const items = list.data?.items ?? [];

  return (
    <div className="animate-fade-in">
      <PageHeader
        title="OTP Center"
        description="Verification codes detected automatically from incoming mail."
        actions={
          <div className="relative w-full sm:w-64">
            <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-subtle" />
            <Input className="pl-9" placeholder="Search code, sender…" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} aria-label="Search codes" />
          </div>
        }
      />

      {list.isError ? (
        <Card><ErrorState error={list.error} onRetry={() => list.refetch()} /></Card>
      ) : list.isLoading ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-48 rounded-xl" />)}</div>
      ) : items.length === 0 ? (
        <Card>
          <EmptyState
            icon={KeyRound}
            title={q ? "No matching codes" : "No codes right now"}
            description="When an email containing a verification code arrives, it shows up here instantly. Codes disappear when their message expires."
          />
        </Card>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {items.map((otp) => <OTPCard key={otp.id} otp={otp} now={now} />)}
          </div>
          {list.data && list.data.pagination.pages > 1 && (
            <Card className="mt-4"><Pagination pagination={list.data.pagination} onPage={setPage} /></Card>
          )}
        </>
      )}

      <p className="mt-6 text-xs text-subtle">
        Detection uses keywords, sender rules and message context; not every number is treated as a code. Tune the rules in Settings → Retention & OTP.
      </p>
    </div>
  );
}
