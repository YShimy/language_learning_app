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
