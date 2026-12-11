// Push notifications only: no offline caching, so the app never shows stale mail.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

self.addEventListener("push", (event) => {
  let data = {};
  try { data = event.data ? event.data.json() : {}; } catch { /* ignore malformed payloads */ }
  event.waitUntil(
    self.registration.showNotification(data.title || "New email", {
      body: data.body || "",
      tag: data.tag,
      icon: "/icon-192.png",
      data: { url: data.url || "/inbox" },
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  // Same-origin paths only.
  const raw = event.notification.data && event.notification.data.url;
  const url = typeof raw === "string" && /^\/(?!\/)/.test(raw) ? raw : "/inbox";
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    if (windows.length) {
      await windows[0].focus();
      windows[0].postMessage({ type: "open", url });
    } else {
      await self.clients.openWindow(url);
    }
  })());
});
