// Logging in and out: the screens before the app, and the account part of Settings.

import { type AccountUser, ApiError, api, auth, type LoggedIn } from "./api";
import { h, render } from "./dom";

const MIN_PASSWORD = 8;
// What this device remembers about one person; it must not carry over to the next.
const PERSONAL_KEYS = ["deutsch.reminderHour", "deutsch.streakHour", "deutsch.celebrated"];

type Mode = "login" | "signup";

/** Start fresh with a new login: every screen and cache in memory was someone else's. */
async function enter(r: LoggedIn) {
  if (auth.lastUser && auth.lastUser !== r.user.username) await forgetDevice();
  auth.logIn(r.token, r.user);
  location.hash = "#/review";
  location.reload();
}

/** Forget the previous person's settings, and stop their reminders on this device. */
async function forgetDevice() {
  PERSONAL_KEYS.forEach((k) => localStorage.removeItem(k));
  try {
    const reg = await navigator.serviceWorker?.getRegistration();
    await (await reg?.pushManager?.getSubscription())?.unsubscribe();
  } catch {
    // No push on this device.
  }
}

export async function logOut() {
  try {
    const reg = await navigator.serviceWorker?.getRegistration();
    const sub = await reg?.pushManager?.getSubscription();
    if (sub) await api.pushUnsubscribe(sub.endpoint);
  } catch {
    // Offline or already logged out: the reminder still stops on this device below.
  }
  await api.logOut().catch(() => undefined);
  await forgetDevice();
  auth.clear();
  location.hash = "#/login";
  location.reload();
}

// --- Form pieces --------------------------------------------------------------

function field(label: string, input: HTMLInputElement, hint?: string) {
  return h("label", { class: "field" }, label, input, hint ? h("span", { class: "hint-line" }, hint) : null);
}

function usernameInput() {
  return h("input", { type: "text", name: "username", autocomplete: "username", autocapitalize: "none", autocorrect: "off", spellcheck: "false", maxlength: "24", required: "" });
}

function passwordInput(kind: "current-password" | "new-password", name = "password") {
  const min = kind === "new-password" ? MIN_PASSWORD : 1;
  return h("input", { type: "password", name, autocomplete: kind, minlength: String(min), maxlength: "128", required: "" });
}

function checkbox(label: string, checked: boolean, onchange?: (on: boolean) => void) {
  const box = h("input", { type: "checkbox", ...(checked ? { checked: "" } : {}), onchange: () => onchange?.(box.checked) });
  return { box, el: h("label", { class: "check" }, box, h("span", {}, label)) };
}

/** A form that shows what went wrong under its fields and can't be sent twice. */
function form(button: string, send: () => Promise<void>, ...children: (Node | null)[]) {
  const error = h("p", { class: "error small", role: "alert", hidden: "" });
  const submit = h("button", { class: "primary", type: "submit" }, button);
  const onsubmit = async (e: Event) => {
    e.preventDefault();
    if (submit.disabled) return;
    submit.disabled = true;
    submit.textContent = "One moment…";
    error.hidden = true;
    try {
      await send();
    } catch (err) {
      error.textContent = err instanceof ApiError ? err.message : String(err);
      error.hidden = false;
    } finally {
      submit.disabled = false;
      submit.textContent = button;
    }
  };
  return h("form", { class: "group", onsubmit }, ...children, error, submit);
}

// --- Log in and sign up ---------------------------------------------------------

export function loginView(view: HTMLElement, mode: Mode = "login") {
  const username = usernameInput();
  const password = passwordInput(mode === "login" ? "current-password" : "new-password");
  const show = checkbox("Show password", false, (on) => (password.type = on ? "text" : "password"));
  const remember = checkbox("Remember me on this device", true);
  username.value = mode === "login" ? auth.lastUser : "";

  const send = async () => {
    const who = { username: username.value.trim(), password: password.value, remember: remember.box.checked };
    if (mode === "login") return enter(await api.logIn(who));
    await enter(await api.signUp({ ...who, timezone: Intl.DateTimeFormat().resolvedOptions().timeZone }));
  };
  const tab = (id: Mode, label: string) =>
    h("button", { type: "button", class: id === mode ? "active" : "", "aria-pressed": String(id === mode), onclick: () => loginView(view, id) }, label);
  const closed = h("p", { class: "muted small", hidden: "" });

  const fields = form(
    mode === "login" ? "Log in" : "Create account",
    send,
    field("Username", username, mode === "signup" ? "3 to 24 letters or digits, no spaces" : undefined),
    field("Password", password, mode === "signup" ? `At least ${MIN_PASSWORD} characters` : undefined),
    show.el,
    remember.el,
  );
  render(
    view,
    h(
      "div",
      { class: "welcome" },
      h("img", { src: "/icon.svg", alt: "", width: "72", height: "72" }),
      h("h1", {}, "Deutsch"),
      h("p", { class: "muted" }, "German from zero to A2, a few minutes a day."),
    ),
    h("div", { class: "segmented", role: "group", "aria-label": "Log in or sign up" }, tab("login", "Log in"), tab("signup", "Sign up")),
    closed,
    fields,
    h(
      "p",
      { class: "muted small center" },
      mode === "login"
        ? "Forgot your password? Ask the person who gave you this app to reset it."
        : "There is no email, so nobody can send you a new password. Pick one you'll remember.",
    ),
  );
  if (mode === "signup") {
    void api.authStatus().then(
      (s) => {
        if (s.signup_open) return;
        closed.textContent = s.signup_note;
        closed.hidden = false;
        fields.hidden = true;
      },
      () => undefined, // sending the form will say what is wrong
    );
  }
}

// --- The owner's first login ------------------------------------------------------

/** For the owner: set a username and password with the app's API key. Shown once on
 * the phone that already has the key; also the way back in at #/setup. */
export function setupView(view: HTMLElement) {
  const hasKey = auth.usesApiKey;
  const key = h("input", { type: "password", autocomplete: "off", required: "" });
  const username = usernameInput();
  const password = passwordInput("new-password");
  const show = checkbox("Show password", false, (on) => (password.type = on ? "text" : "password"));
  const send = async () => {
    const who = { username: username.value.trim(), password: password.value };
    await enter(await api.claim(who, hasKey ? auth.credential : key.value.trim()));
  };
  render(
    view,
    h("h1", {}, "Set up your login"),
    h(
      "p",
      { class: "muted" },
      hasKey
        ? "This app now has accounts. Choose your username and password once: your streak, words and lessons stay exactly as they are, and then other people can sign up."
        : "For the owner of this app: the API key lets you choose a new username and password.",
    ),
    form(
      "Save and continue",
      send,
      hasKey ? null : field("API key", key),
      field("Username", username, "3 to 24 letters or digits, no spaces"),
      field("Password", password, `At least ${MIN_PASSWORD} characters`),
      show.el,
    ),
    hasKey ? null : h("a", { class: "linklike center", href: "#/login" }, "← Back to log in"),
  );
}

// --- Settings -------------------------------------------------------------------------

export function accountSection(user: AccountUser | null) {
  const section = h("section", { class: "group" });
  const panel = h("div", { class: "group-inner", hidden: "" });
  let open = "";
  const toggle = (name: string, make: () => HTMLElement) => {
    open = open === name ? "" : name;
    panel.hidden = !open;
    if (open) render(panel, make());
  };

  const passwordForm = () => {
    const current = passwordInput("current-password", "current");
    const next = passwordInput("new-password", "new");
    const show = checkbox("Show passwords", false, (on) => [current, next].forEach((i) => (i.type = on ? "text" : "password")));
    const send = async () => {
      const r = await api.changePassword(current.value, next.value);
      auth.logIn(r.token, r.user);
      render(panel, h("p", { class: "ok small", role: "status" }, "Password changed. Your other devices are logged out."));
      open = "";
    };
    return form("Change password", send, field("Current password", current), field("New password", next, `At least ${MIN_PASSWORD} characters`), show.el);
  };
  const deleteForm = () => {
    const password = passwordInput("current-password");
    const send = async () => {
      await api.deleteAccount(password.value);
      await forgetDevice();
      auth.clear();
      location.hash = "#/login";
      location.reload();
    };
    return form(
      "Delete everything",
      send,
      h("p", { class: "small" }, "This deletes your words, streak and progress for good. Nobody can bring them back."),
      field("Password", password),
    );
  };

  render(
    section,
    h(
      "div",
      { class: "row" },
      h("div", {}, h("b", {}, user?.username ?? "Your account"), h("p", { class: "muted small" }, user?.is_admin ? "Owner of this app" : "Your progress is only visible to you")),
      h("button", { class: "secondary compact", type: "button", onclick: () => void logOut() }, "Log out"),
    ),
    h("button", { class: "secondary", type: "button", onclick: () => toggle("password", passwordForm) }, "Change password"),
    user && !user.is_admin ? h("button", { class: "linklike danger", type: "button", onclick: () => toggle("delete", deleteForm) }, "Delete my account") : null,
    panel,
  );
  return section;
}
