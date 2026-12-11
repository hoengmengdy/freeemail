import { useCallback, useState } from "react";
import { toast } from "sonner";

export async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    /* fall through to legacy path */
  }
  const area = document.createElement("textarea");
  area.value = text;
  area.setAttribute("readonly", "");
  area.style.position = "fixed";
  area.style.opacity = "0";
  document.body.appendChild(area);
  area.select();
  let ok = false;
  try {
    ok = document.execCommand("copy");
  } catch {
    ok = false;
  }
  area.remove();
  return ok;
}

export function useCopy(resetMs = 1500) {
  const [copied, setCopied] = useState<string | null>(null);
  const copy = useCallback(
    async (text: string, label = "Copied to clipboard") => {
      const ok = await copyText(text);
      if (ok) {
        setCopied(text);
        toast.success(label);
        setTimeout(() => setCopied((c) => (c === text ? null : c)), resetMs);
      } else {
        toast.error("Copy failed. Select and copy manually.");
      }
      return ok;
    },
    [resetMs],
  );
  return { copy, copied };
}
