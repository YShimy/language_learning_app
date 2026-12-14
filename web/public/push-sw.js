// Loaded into the generated service worker (workbox importScripts).
// Shows the daily reminder and opens the review screen when tapped.
self.addEventListener("push", (event) => {
  let data = { title: "Zeit für Deutsch!", body: "", url: "/#/review" };
  try {
    data = { ...data, ...event.data.json() };
  } catch {
    // Non-JSON payload: keep the defaults.
  }
  event.waitUntil(
    self.registration.showNotification(data.title, {
      body: data.body,
      icon: "/icon-192.png",
      badge: "/icon-192.png",
      data: { url: data.url },
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = event.notification.data?.url ?? "/";
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((windows) => {
      for (const w of windows) {
        if ("focus" in w) {
          w.navigate(url);
          return w.focus();
        }
      }
      return self.clients.openWindow(url);
    }),
  );
});
