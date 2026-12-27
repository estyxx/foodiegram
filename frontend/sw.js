// Dispensa service worker: an offline app shell and the last-loaded data, while
// staying fresh online (network-first, falling back to cache only when offline).
const CACHE = "dispensa-v9";

// The app shell: enough to open offline and render the frame. The rest of the JS
// modules and any data are cached at runtime on first online use.
const SHELL = [
  "/",
  "/index.html",
  "/css/tokens.css",
  "/css/base.css",
  "/css/ui/button.css",
  "/css/ui/chip.css",
  "/css/ui/dialog.css",
  "/css/ui/field.css",
  "/css/ui/page.css",
  "/css/ui/state-message.css",
  "/css/ui/swipe-row.css",
  "/css/ui/switcher.css",
  "/css/ui/week-stepper.css",
  "/css/components.css",
  "/css/calories.css",
  "/css/move.css",
  "/css/exercises.css",
  "/css/shell.css",
  "/js/main.js",
  "/manifest.webmanifest",
  "/icons/icon-192.png",
  "/icons/dispensa-icon-512.svg",
  "/icons/dispensa-favicon.svg",
  "/icons/apple-touch-icon.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(CACHE);
      await cache.addAll(SHELL);
      await self.skipWaiting();
    })(),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      const names = await caches.keys();
      await Promise.all(
        names.filter((name) => name !== CACHE).map((name) => caches.delete(name)),
      );
      await self.clients.claim();
    })(),
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") {
    return;
  }
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) {
    return;
  }
  // Sign-in is a chain of redirects that set cookies; it must reach the network
  // untouched, and must never be answered with the cached app shell.
  if (url.pathname.startsWith("/auth/")) {
    return;
  }
  event.respondWith(
    (async () => {
      try {
        // Revalidate every file with the server instead of letting the browser's
        // own cache decide. A navigation cannot take options, and is always
        // fetched fresh anyway.
        const response =
          request.mode === "navigate"
            ? await fetch(request)
            : await fetch(request, { cache: "no-cache" });
        if (response.ok) {
          const cache = await caches.open(CACHE);
          cache.put(request, response.clone());
        }
        return response;
      } catch (error) {
        const cached = await caches.match(request);
        if (cached) {
          return cached;
        }
        if (request.mode === "navigate") {
          const shell = await caches.match("/");
          if (shell) {
            return shell;
          }
        }
        throw error;
      }
    })(),
  );
});

// "Time's up" (D63) and exercise nudges (D64), while the app is closed or the phone
// locked.
// iOS requires every push to show a notification, so there is no silent path.
self.addEventListener("push", (event) => {
  /** @type {{ title?: string, body?: string, tag?: string, url?: string | null }} */
  let message = {};
  try {
    message = event.data ? event.data.json() : {};
  } catch {
    message = {};
  }
  event.waitUntil(
    self.registration.showNotification(message.title || "Dispensa", {
      body: message.body || "",
      tag: message.tag,
      data: { url: message.url || null },
      icon: "/icons/icon-192.png",
      badge: "/icons/icon-192.png",
    }),
  );
});

// Tapping the notification brings the app back, or opens it, on the page the
// message names. Same-page hash links do not reload, so cooking mode survives.
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = event.notification.data?.url;
  event.waitUntil(
    (async () => {
      const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
      const open = windows.find((client) => "focus" in client);
      if (!open) {
        await self.clients.openWindow(url || "/");
        return;
      }
      await open.focus();
      if (url) {
        // Refused for a page this worker does not control yet.
        await open.navigate(url).catch(() => self.clients.openWindow(url));
      }
    })(),
  );
});
