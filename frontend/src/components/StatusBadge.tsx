import { Badge } from "@/components/ui/badge";

const MAP: Record<string, { variant: "success" | "warning" | "destructive" | "secondary"; label: string }> = {
  active: { variant: "success", label: "Active" },
  verified: { variant: "success", label: "Verified" },
  pending: { variant: "warning", label: "Pending DNS" },
  failed: { variant: "destructive", label: "Check failed" },
  disabled: { variant: "secondary", label: "Disabled" },
  expired: { variant: "secondary", label: "Expired" },
};

export function StatusBadge({ status }: { status: string }) {
  const s = MAP[status] ?? { variant: "secondary" as const, label: status };
  return (
    <Badge variant={s.variant}>
      <span className="size-1.5 rounded-full bg-current" />
      {s.label}
    </Badge>
  );
}
