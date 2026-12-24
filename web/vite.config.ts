import { defineConfig } from "vite";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  plugins: [
    VitePWA({
      registerType: "autoUpdate",
      includeAssets: ["icon.svg", "apple-touch-icon.png"],
      manifest: {
        name: "Deutsch",
        short_name: "Deutsch",
        description: "Review German words and mistakes with spaced repetition",
        theme_color: "#0c0f14",
        background_color: "#0c0f14",
        display: "standalone",
        start_url: "/",
        icons: [
          { src: "icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "icon-512.png", sizes: "512x512", type: "image/png" },
          { src: "icon-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
        ],
      },
      workbox: {
        // Cache the app shell only. API responses are never cached: a stale
        // "due" list would make you review the wrong cards.
        // Inter: only the Latin subset (it covers ä ö ü ß) is kept for offline use.
        globPatterns: ["**/*.{js,css,html,svg,png}", "**/inter-latin-wght-normal-*.woff2"],
        globIgnores: ["push-sw.js"],
        navigateFallback: "/index.html",
        // Push and notification-click handlers live in public/push-sw.js.
        importScripts: ["push-sw.js"],
      },
    }),
  ],
});
