import { useMutation } from "@tanstack/react-query";
import { Bell, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { usePush, type PushState } from "@/hooks/usePush";
import { pushApi } from "@/services/api";

const DISMISS_KEY = "push-banner-dismissed";

const HELP: Record<PushState, string> = {
  loading: "Checking this device…",
  unsupported: "This browser does not support notifications. Try Chrome or Safari.",
  install: "On iPhone, first add this app to your Home Screen (Share → Add to Home Screen), then open it from there.",
  disabled: "Notifications are not configured on the server.",
  blocked: "Notifications are blocked. Allow them for this site in your browser or phone settings.",
  off: "Get an alert on this device when a new email or code arrives.",
  on: "This device gets an alert when a new email or code arrives.",
};

function useEnable(enable: () => Promise<void>) {
  return useMutation({
    mutationFn: enable,
    onSuccess: () => toast.success("Notifications are on"),
    onError: (e: Error) => toast.error(e.message),
  });
}

/** Prompt shown on the Inbox until notifications are on or the owner dismisses it. */
export function NotificationBanner() {
  const { state, enable } = usePush();
  const [hidden, setHidden] = useState(() => localStorage.getItem(DISMISS_KEY) === "1");
  const turnOn = useEnable(enable);
  if (hidden || (state !== "off" && state !== "install")) return null;
  return (
    <div className="mb-3 flex items-center gap-3 rounded-xl border border-primary/30 bg-primary-soft p-3">
      <Bell className="size-5 shrink-0 text-violet-300" />
      <p className="min-w-0 flex-1 text-sm">{HELP[state]}</p>
      {state === "off" && <Button size="sm" loading={turnOn.isPending} onClick={() => turnOn.mutate()}>Turn on</Button>}
      <Button variant="ghost" size="icon-sm" aria-label="Dismiss" onClick={() => { localStorage.setItem(DISMISS_KEY, "1"); setHidden(true); }}>
        <X />
      </Button>
    </div>
  );
}

export function NotificationsTab() {
  const { state, enable, disable } = usePush();
  const turnOn = useEnable(enable);
  const turnOff = useMutation({ mutationFn: disable, onError: (e: Error) => toast.error(e.message) });
  const test = useMutation({
    mutationFn: pushApi.test,
    onSuccess: ({ sent }) => (sent ? toast.success(`Sent to ${sent} device(s)`) : toast.error("No device received it. Turn notifications off and on again.")),
    onError: (e: Error) => toast.error(e.message),
  });
  return (
    <Card>
      <CardHeader>
        <CardTitle>Notifications on this device</CardTitle>
        <CardDescription>{HELP[state]}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-wrap gap-2">
        {state === "off" && <Button loading={turnOn.isPending} onClick={() => turnOn.mutate()}><Bell /> Turn on notifications</Button>}
        {state === "on" && (
          <>
            <Button loading={test.isPending} onClick={() => test.mutate()}><Bell /> Send a test</Button>
            <Button variant="secondary" loading={turnOff.isPending} onClick={() => turnOff.mutate()}>Turn off</Button>
          </>
        )}
      </CardContent>
    </Card>
  );
}
