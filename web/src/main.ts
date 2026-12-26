import "@fontsource-variable/inter";
import "./style.css";
import { adminView } from "./admin";
import { accountSection, loginView, setupView } from "./account";
import { type AccountUser, ApiError, api, auth, setLoggedOutHandler, setSlowHandler } from "./api";
import { h, icon, render } from "./dom";
import { homeView } from "./home";
import { applyPalette, applyTheme, PALETTES, savedPalette, savedTheme, setPalette, setTheme, watchSystemTheme, type Theme } from "./theme";
import { courseView } from "./course";
import { grammarView } from "./grammar";
import { practiceView } from "./practice";
import { talkView } from "./talk";
import { vocabView } from "./vocab";
import { animateScreens, moveTabPill, pop, slideFrom } from "./fx";
import { canSpeak, naturalVoice, savedSpeed, setSpeed, speak, SPEED_MAX, SPEED_MIN } from "./speech";

let view = document.getElementById("view")!;

/** Give the next screen an element of its own. A screen that is still loading when
 * you move on then finishes in one that is no longer shown, and can't draw over
 * the new screen. */
function newScreen() {
  const next = view.cloneNode(false) as HTMLElement;
  view.replaceWith(next);
  view = next;
  animateScreens(view);
}

const status = h("div", { class: "status", hidden: "" }, "Waking the server, this can take up to a minute…");
document.body.prepend(status);
setSlowHandler((slow) => (status.hidden = !slow));

let me: AccountUser | null = null; // who is logged in, once the server has said so

setLoggedOutHandler(() => {
  auth.clear();
  me = null;
  location.hash = "#/login";
});

function showError(err: unknown) {
  if (err instanceof ApiError && err.status === 401) return; // the login screen is on its way
  const msg = err instanceof ApiError ? err.message : String(err);
  render(
    view,
    h("div", { class: "notice" }, h("p", { class: "error" }, msg), h("button", { type: "button", onclick: () => location.reload() }, "Try again")),
  );
}

/** showError, for as long as the screen that asked for it is still the one shown. */
function errorsHere() {
  const mine = view;
  return (err: unknown) => {
    if (mine === view) showError(err);
  };
}

// --- Review ------------------------------------------------------------------

function reviewView() {
  void homeView(view, errorsHere());
}

// --- Import ------------------------------------------------------------------

function importView() {
  const input = h("textarea", {
    id: "import-text",
    rows: "10",
    placeholder: "Paste a lesson report with WORTSCHATZ and FEHLER sections…",
  });
  const out = h("div", { class: "result", hidden: "" });
  const run = async () => {
    if (!input.value.trim()) return;
    out.hidden = false;
    try {
      const r = await api.importText(input.value);
      render(
        out,
        h(
          "div",
          { class: "done" },
          h("span", { class: "done-icon" }, icon("check")),
          h(
            "div",
            {},
            h("b", {}, "Imported"),
            h("p", { class: "muted small" }, `Words: ${r.words_created} new, ${r.words_updated} updated`),
            h("p", { class: "muted small" }, `Mistakes: ${r.mistakes_created} new, ${r.mistakes_seen_again} seen again`),
          ),
        ),
        r.skipped.length ? h("p", { class: "error" }, `${r.skipped.length} line(s) skipped:`) : null,
        r.skipped.length ? h("ul", {}, ...r.skipped.map((s) => h("li", {}, `${s.line} (${s.reason})`))) : null,
      );
      if (!r.skipped.length) input.value = "";
    } catch (err) {
      render(out, h("p", { class: "error" }, err instanceof ApiError ? err.message : String(err)));
    }
  };
  render(
    view,
    h("h1", {}, "Import"),
    h(
      "p",
      { class: "muted" },
      "Paste a lesson report. WORTSCHATZ lines (“der Vater, die Väter = father | example”) become words, FEHLER lines (“wrong -> correct -> rule”) become mistakes.",
    ),
    h("div", { class: "group" }, h("label", { class: "field", for: "import-text" }, "Lesson report"), input),
    h("button", { class: "primary", onclick: run }, "Import"),
    out,
  );
}

// --- Words -------------------------------------------------------------------

function wordsView() {
  void vocabView(view, errorsHere());
}

// --- Settings ----------------------------------------------------------------

function settingsView() {
  render(
    view,
    h("h1", {}, "Settings"),
    accountSection(me),
    auth.isAdmin ? h("a", { class: "button secondary", href: "#/people" }, "People and sign-up") : null,
    appearanceSection(),
    canSpeak ? voiceSection() : null,
    reminderSection(),
    h("a", { class: "button secondary", href: "#/import" }, "Import a lesson report"),
  );
}

function appearanceSection() {
  const options: { id: Theme; label: string }[] = [
    { id: "system", label: "System" },
    { id: "light", label: "Light" },
    { id: "dark", label: "Dark" },
  ];
  const buttons = options.map((o) =>
    h("button", { type: "button", "aria-pressed": String(savedTheme() === o.id), class: savedTheme() === o.id ? "active" : "", onclick: () => pick(o.id) }, o.label),
  );
  const pick = (theme: Theme) => {
    setTheme(theme);
    buttons.forEach((b, i) => {
      const on = options[i].id === theme;
      b.classList.toggle("active", on);
      b.setAttribute("aria-pressed", String(on));
    });
  };
  return h(
    "section",
    { class: "group" },
    h("b", {}, "Appearance"),
    h("div", { class: "segmented", role: "group", "aria-label": "Appearance" }, ...buttons),
    h("p", { class: "muted small" }, "System follows your phone's setting."),
    h("b", { class: "sub-head" }, "Colour"),
    paletteRow(),
  );
}

function paletteRow() {
  const label = h("span", { class: "muted small" }, PALETTES.find((p) => p.id === savedPalette())!.label);
  const swatches = PALETTES.map((p) =>
    h(
      "button",
      {
        type: "button",
        class: "swatch",
        style: `--sw-light: ${p.light}; --sw-dark: ${p.dark}`,
        "aria-label": p.label,
        "aria-pressed": String(savedPalette() === p.id),
        onclick: (e: Event) => {
          setPalette(p.id);
          swatches.forEach((b, i) => b.setAttribute("aria-pressed", String(PALETTES[i].id === p.id)));
          label.textContent = p.label;
          pop(e.currentTarget as Element);
        },
      },
      h("span", { class: "swatch-check", "aria-hidden": "true" }, icon("check")),
    ),
  );
  return h("div", { class: "palette-row" }, h("div", { class: "swatches", role: "group", "aria-label": "Colour" }, ...swatches), label);
}

function voiceSection() {
  const shown = () => `${Math.round(savedSpeed() * 100)}%`;
  const voiceStatus = h("p", { class: "muted small" }, "");
  void naturalVoice().then((on) => {
    voiceStatus.textContent = on
      ? "Voice: natural (Google neural voice)."
      : "Voice: your phone's built-in voice. The natural voice turns on once its key is set on the server.";
  });
  const value = h("span", { class: "muted small", "aria-live": "polite" }, shown());
  const slider = h("input", {
    type: "range",
    min: String(SPEED_MIN),
    max: String(SPEED_MAX),
    step: "0.05",
    value: String(savedSpeed()),
    "aria-label": "Speaking speed",
    oninput: (e: Event) => {
      setSpeed(Number((e.target as HTMLInputElement).value));
      value.textContent = shown();
    },
  });
  return h(
    "section",
    { class: "group" },
    h("div", { class: "row-between" }, h("b", {}, "Voice speed"), value),
    h("div", { class: "speed" }, h("span", { class: "muted small" }, "Slower"), slider, h("span", { class: "muted small" }, "Faster")),
    h("button", { class: "secondary", type: "button", onclick: () => speak("Guten Morgen! Wie geht es dir heute?") }, icon("speaker"), "Test the voice"),
    h("p", { class: "muted small" }, "Every Listen button uses this speed. Slow plays about a quarter slower again."),
    voiceStatus,
  );
}

function reminderSection() {
  const section = h("section", { class: "group" });
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
    section.append(
      h("p", { class: "muted small" }, "Not available here. On iPhone, add the app to the Home Screen first, then open it from there."),
    );
    return section;
  }
  const hour = h("select", {});
  for (let i = 0; i < 24; i++) hour.append(h("option", { value: String(i) }, `${String(i).padStart(2, "0")}:00`));
  hour.value = localStorage.getItem("deutsch.reminderHour") ?? "19";
  const out = h("p", { class: "small" });
  const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;

  const enable = async () => {
    try {
      if ((await Notification.requestPermission()) !== "granted") throw new Error("Notifications are blocked for this app.");
      const { public_key } = await api.pushPublicKey();
      const reg = await navigator.serviceWorker.ready;
      const sub =
        (await reg.pushManager.getSubscription()) ??
        (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: base64UrlToBytes(public_key) }));
      await api.pushSubscribe(sub.toJSON(), tz, Number(hour.value));
      localStorage.setItem("deutsch.reminderHour", hour.value);
      render(out, h("span", { class: "ok" }, `On: every day from ${hour.selectedOptions[0].text} (${tz}), unless you've already reviewed.`));
    } catch (err) {
      render(out, h("span", { class: "error" }, err instanceof Error ? err.message : String(err)));
    }
  };
  const disable = async () => {
    const sub = await (await navigator.serviceWorker.ready).pushManager.getSubscription();
    if (sub) {
      await api.pushUnsubscribe(sub.endpoint).catch(() => undefined);
      await sub.unsubscribe();
    }
    render(out, h("span", { class: "muted" }, "Reminder off."));
  };
  // The switch reflects whether this device has a push subscription.
  const toggle = h("button", { class: "switch", role: "switch", "aria-checked": "false", "aria-label": "Daily reminder" }, h("i"));
  const setOn = (on: boolean) => {
    toggle.classList.toggle("on", on);
    toggle.setAttribute("aria-checked", String(on));
    hourField.hidden = !on;
  };
  const streakHour = h("select", {});
  for (let i = 0; i < 24; i++) streakHour.append(h("option", { value: String(i) }, `${String(i).padStart(2, "0")}:00`));
  streakHour.value = localStorage.getItem("deutsch.streakHour") ?? "21";
  streakHour.addEventListener("change", async () => {
    try {
      await api.setSettings({ streak_reminder_hour: Number(streakHour.value) });
      localStorage.setItem("deutsch.streakHour", streakHour.value);
    } catch (err) {
      render(out, h("span", { class: "error" }, err instanceof Error ? err.message : String(err)));
    }
  });
  const hourField = h(
    "div",
    { class: "group-inner", hidden: "" },
    h("label", { class: "field" }, "Remind me at", hour),
    h("label", { class: "field" }, "Warn me if my streak is at risk at", streakHour),
  );
  toggle.addEventListener("click", async () => {
    const turningOn = !toggle.classList.contains("on");
    setOn(turningOn);
    if (turningOn) await enable();
    else await disable();
    setOn((await (await navigator.serviceWorker.ready).pushManager.getSubscription()) !== null);
  });
  hour.addEventListener("change", () => enable());
  navigator.serviceWorker.ready
    .then((reg) => reg.pushManager.getSubscription())
    .then((sub) => setOn(sub !== null))
    .catch(() => undefined);
  section.append(
    h(
      "div",
      { class: "row" },
      h("div", {}, h("b", {}, "Daily reminder"), h("p", { class: "muted small" }, "Skipped on days you've already reviewed")),
      toggle,
    ),
    hourField,
    out,
  );
  return section;
}

function base64UrlToBytes(b64url: string): Uint8Array<ArrayBuffer> {
  const b64 = b64url.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(b64url.length / 4) * 4, "=");
  const raw = atob(b64);
  const bytes = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
  return bytes;
}

// --- Router ------------------------------------------------------------------

const routes: Record<string, () => void> = {
  "#/review": reviewView,
  "#/course": () => courseView(view, errorsHere()),
  "#/import": importView,
  "#/words": wordsView,
  "#/grammar": () => practiceView(view, errorsHere()),
  "#/talk": () => talkView(view, errorsHere()),
  "#/settings": settingsView,
  "#/people": () => adminView(view, errorsHere()),
};

let firstRoute = true;
let tabIndex = 0;

function route() {
  newScreen();
  const loggedIn = !!auth.credential;
  const setup = location.hash === "#/setup" || (auth.usesApiKey && !!me?.needs_password);
  const outside = !loggedIn || setup; // no app behind these screens, so no tab bar
  const hash = setup ? "#/setup" : !loggedIn ? "#/login" : location.hash === "#/login" ? "#/review" : location.hash || "#/review";
  if (location.hash !== hash) history.replaceState(null, "", hash);
  document.querySelector<HTMLElement>(".tabs")!.hidden = outside;
  if (outside) return setup ? setupView(view) : loginView(view);
  // The Grammatik tab opens on practice (#/grammar, #/grammar-practice/<slug>); the
  // book is #/grammar-book, and #/grammar/<slug> is one of its chapters.
  // Likewise the Sprechen tab: #/talk (missions), #/talk/aloud, #/talk/listen/<slug>, …
  const tabHash = ["#/grammar", "#/talk"].find((t) => hash.startsWith(t)) ?? hash;
  const lit = ["#/people", "#/import"].includes(tabHash) ? "#/settings" : tabHash; // opened from Settings
  const tabs = [...document.querySelectorAll<HTMLAnchorElement>(".tabs a")];
  tabs.forEach((a) => a.classList.toggle("active", a.getAttribute("href") === lit));
  const idx = tabs.findIndex((a) => a.getAttribute("href") === lit);
  // A move to another tab slides the new screen in from that tab's side; a
  // move within a tab (a chapter, a lesson) keeps the plain rise.
  if (!firstRoute && idx !== -1 && idx !== tabIndex) slideFrom(idx > tabIndex ? 1 : -1);
  moveTabPill(document.querySelector<HTMLElement>(".tabs .pill")!, Math.max(0, idx), firstRoute, tabs[idx]?.querySelector("svg"));
  if (idx !== -1) tabIndex = idx;
  firstRoute = false;
  if (hash === "#/grammar-book" || hash.startsWith("#/grammar/")) return void grammarView(view, errorsHere());
  (routes[tabHash] ?? reviewView)();
}

applyTheme();
applyPalette();
void naturalVoice(); // ask early, so the first Listen tap doesn't wait for it
watchSystemTheme();
window.addEventListener("hashchange", route);

/** Ask the server whose login this is. */
async function identify() {
  try {
    me = await api.me();
    if (!me.needs_password) auth.remember(me);
  } catch (err) {
    // The one auth call where 401 means the saved login is over.
    if (err instanceof ApiError && err.status === 401) auth.clear();
  }
}

async function start() {
  // A phone from before accounts may have to set up its login first. Drawing the
  // app and then replacing it would let the slower screen win, so wait here.
  if (auth.usesApiKey) {
    render(view, h("p", { class: "muted center" }, "Loading…"));
    await identify();
    return route();
  }
  route();
  if (!auth.credential) return;
  await identify();
  // Only Settings shows who you are; a login that is over goes to the login screen.
  if (!auth.credential || location.hash === "#/settings") route();
}
void start();
