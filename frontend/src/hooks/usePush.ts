import { useCallback, useEffect, useState } from "react";
import { pushApi } from "@/services/api";

/** loading | unsupported | install (iPhone: add to Home Screen first) | disabled (server) | blocked | off | on */
export type PushState = "loading" | "unsupported" | "install" | "disabled" | "blocked" | "off" | "on";

const supported = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
const isIOS = () => /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);

function decodeKey(key: string): Uint8Array<ArrayBuffer> {
  const raw = atob((key + "=".repeat((4 - (key.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/"));
  const out = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

async function currentSubscription() {
  const reg = await navigator.serviceWorker.getRegistration("/");
  return (await reg?.pushManager.getSubscription()) ?? null;
}

async function save(sub: PushSubscription) {
  const { endpoint, keys } = sub.toJSON();
  await pushApi.subscribe(endpoint!, { p256dh: keys!.p256dh, auth: keys!.auth });
}

/** Stop this device receiving notifications (also called on sign-out). */
export async function disablePush() {
  if (!supported()) return;
  const sub = await currentSubscription();
  if (!sub) return;
  await pushApi.unsubscribe(sub.endpoint).catch(() => undefined);
  await sub.unsubscribe();
}

export function usePush() {
  const [state, setState] = useState<PushState>("loading");
  const [key, setKey] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async (): Promise<PushState> => {
      if (!supported()) return isIOS() ? "install" : "unsupported";
      const config = await pushApi.config();
      if (!config.enabled || !config.public_key) return "disabled";
      if (!cancelled) setKey(config.public_key);
      if (Notification.permission === "denied") return "blocked";
      const reg = await navigator.serviceWorker.register("/sw.js");
      const sub = Notification.permission === "granted" ? await reg.pushManager.getSubscription() : null;
      if (!sub) return "off";
      await save(sub); // keep the server in step with this device
      return "on";
    })()
      .catch((): PushState => "unsupported")
      .then((s) => { if (!cancelled) setState(s); });
    return () => { cancelled = true; };
  }, []);

  // Must be called from a tap: browsers ignore permission prompts otherwise.
  const enable = useCallback(async () => {
    if (!key) return;
    const permission = await Notification.requestPermission();
    if (permission !== "granted") {
      if (permission === "denied") setState("blocked");
      throw new Error("Notifications were not allowed.");
    }
    const reg = await navigator.serviceWorker.ready;
    const options = { userVisibleOnly: true, applicationServerKey: decodeKey(key) };
    let sub: PushSubscription;
    try {
      sub = await reg.pushManager.subscribe(options);
    } catch {
      // Left over from a different server key: replace it.
      await (await reg.pushManager.getSubscription())?.unsubscribe();
      sub = await reg.pushManager.subscribe(options);
    }
    await save(sub);
    setState("on");
  }, [key]);

  const disable = useCallback(async () => {
    await disablePush();
    setState("off");
  }, []);

  return { state, enable, disable };
}
