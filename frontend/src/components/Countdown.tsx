import { Timer } from "lucide-react";
import { useNow } from "@/hooks/useNow";
import { cn, countdown } from "@/lib/utils";

/** Live "expires in mm:ss" indicator for messages. */
export function Countdown({ to, className, compact }: { to: string; className?: string; compact?: boolean }) {
  const now = useNow(1000);
  const left = countdown(to, now);
  const urgent = left !== null && new Date(to).getTime() - now < 60_000;
  return (
    <span
      className={cn("inline-flex items-center gap-1 tabular text-xs", urgent ? "text-amber-400" : "text-muted-foreground", className)}
      title={`Auto-deletes at ${new Date(to).toLocaleTimeString()}`}
    >
      <Timer className="size-3" />
      {left ? (compact ? left : `Expires in ${left}`) : "Expired"}
    </span>
  );
}
