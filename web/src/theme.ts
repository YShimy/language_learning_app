// Light/dark appearance, chosen in Settings and remembered on this device.
// "system" follows the phone. index.html applies the saved choice before the
// first paint, so the app never flashes the wrong colours.

export type Theme = "system" | "light" | "dark";

const KEY = "deutsch.theme";
// Must match --background in style.css for each palette (the iOS status bar area).
const BAR = { light: "#f6f7f9", dark: "#0a0d12" };

export function savedTheme(): Theme {
  const t = localStorage.getItem(KEY);
  return t === "light" || t === "dark" ? t : "system";
}

export function effectiveTheme(theme: Theme, systemDark: boolean): "light" | "dark" {
  return theme === "system" ? (systemDark ? "dark" : "light") : theme;
}

const systemQuery = () => window.matchMedia("(prefers-color-scheme: dark)");

export function applyTheme(theme: Theme = savedTheme()) {
  const root = document.documentElement;
  if (theme === "system") root.removeAttribute("data-theme");
  else root.setAttribute("data-theme", theme);
  const meta = document.querySelector<HTMLMetaElement>('meta[name="theme-color"]');
  meta?.setAttribute("content", BAR[effectiveTheme(theme, systemQuery().matches)]);
}

export function setTheme(theme: Theme) {
  if (theme === "system") localStorage.removeItem(KEY);
  else localStorage.setItem(KEY, theme);
  applyTheme(theme);
}

// Keep the status bar colour right when the phone switches and the app follows it.
export function watchSystemTheme() {
  systemQuery().addEventListener("change", () => {
    if (savedTheme() === "system") applyTheme("system");
  });
}

// Accent palettes. The colours live in style.css ([data-palette]); these are the
// same values for the swatches in Settings and for the confetti.
export const PALETTES = [
  { id: "emerald", label: "Emerald", light: "#047857", dark: "#34d399" },
  { id: "ocean", label: "Ocean", light: "#1d4ed8", dark: "#60a5fa" },
  { id: "violet", label: "Violet", light: "#6d28d9", dark: "#a78bfa" },
  { id: "rose", label: "Rose", light: "#be123c", dark: "#fb7185" },
  { id: "sunset", label: "Sunset", light: "#c2410c", dark: "#fb923c" },
  { id: "graphite", label: "Graphite", light: "#18181b", dark: "#e4e4e7" },
] as const;
export type Palette = (typeof PALETTES)[number]["id"];

const PALETTE_KEY = "deutsch.palette";

export function savedPalette(): Palette {
  const p = localStorage.getItem(PALETTE_KEY);
  return PALETTES.some((x) => x.id === p) ? (p as Palette) : "emerald";
}

export function applyPalette(p: Palette = savedPalette()) {
  if (p === "emerald") document.documentElement.removeAttribute("data-palette");
  else document.documentElement.setAttribute("data-palette", p);
}

export function setPalette(p: Palette) {
  if (p === "emerald") localStorage.removeItem(PALETTE_KEY);
  else localStorage.setItem(PALETTE_KEY, p);
  applyPalette(p);
}

/** The current accent, as hex, for the mode the page is showing. */
export function accentHex(): string {
  const p = PALETTES.find((x) => x.id === savedPalette())!;
  return effectiveTheme(savedTheme(), systemQuery().matches) === "dark" ? p.dark : p.light;
}
