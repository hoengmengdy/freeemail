import { Check, Copy } from "lucide-react";
import { Button, type ButtonProps } from "@/components/ui/button";
import { useCopy } from "@/hooks/useCopy";

export function CopyButton({
  value,
  label,
  toastLabel,
  ...props
}: { value: string; label?: string; toastLabel?: string } & Omit<ButtonProps, "onClick" | "value">) {
  const { copy, copied } = useCopy();
  const done = copied === value;
  return (
    <Button
      variant="ghost"
      size={label ? "sm" : "icon-sm"}
      aria-label={label ?? `Copy ${value}`}
      title="Copy"
      onClick={(e) => {
        e.stopPropagation();
        void copy(value, toastLabel);
      }}
      {...props}
    >
      {done ? <Check className="text-success" /> : <Copy />}
      {label}
    </Button>
  );
}
