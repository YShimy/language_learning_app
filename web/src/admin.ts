// The admin screen (Settings → People): who uses the app, a new password for
// someone who forgot theirs, and whether strangers can still sign up.

import { type AdminOverview, api, type UserRow } from "./api";
import { h, render } from "./dom";

/** "today", "yesterday", "5 days ago"; by calendar day on this phone. */
export function lastSeen(iso: string | null, now = new Date()): string {
  if (!iso) return "never here";
  const midnight = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const days = Math.max(0, Math.round((midnight(now) - midnight(new Date(iso))) / 86_400_000));
  return days === 0 ? "here today" : days === 1 ? "here yesterday" : `here ${days} days ago`;
}

export async function adminView(view: HTMLElement, onError: (e: unknown) => void) {
  render(view, h("p", { class: "muted center" }, "Loading…"));
  let data: AdminOverview;
  try {
    data = await api.adminUsers();
  } catch (err) {
    return onError(err);
  }
  const again = () => void adminView(view, onError);
  const learners = data.users.filter((u) => !u.is_admin);

  render(
    view,
    h("a", { class: "linklike", href: "#/settings" }, "← Settings"),
    h("h1", {}, "People"),
    signupCard(data, onError),
    learners.length
      ? h("ul", { class: "people" }, ...learners.map((u) => personCard(u, again, onError)))
      : h("div", { class: "empty-state" }, h("p", {}, "Nobody has signed up yet. Send them the link to this app.")),
    h("p", { class: "muted small" }, "You see when people were here and their streak, not their words, mistakes or answers."),
  );
}

function signupCard(data: AdminOverview, onError: (e: unknown) => void) {
  const toggle = h("button", { class: `switch${data.signup_open ? " on" : ""}`, type: "button", role: "switch", "aria-checked": String(data.signup_open), "aria-label": "Sign-up open" }, h("i"));
  toggle.addEventListener("click", async () => {
    const open = !toggle.classList.contains("on");
    toggle.classList.toggle("on", open);
    toggle.setAttribute("aria-checked", String(open));
    try {
      await api.adminSignup(open);
    } catch (err) {
      onError(err);
    }
  });
  return h(
    "section",
    { class: "group" },
    h(
      "div",
      { class: "row" },
      h("div", {}, h("b", {}, "Sign-up open"), h("p", { class: "muted small" }, `Anyone with the link can join. ${data.users.length} of ${data.max_users} places used.`)),
      toggle,
    ),
  );
}

function personCard(u: UserRow, again: () => void, onError: (e: unknown) => void) {
  const panel = h("div", { class: "group-inner", hidden: "" });
  // Both buttons end someone's access, so each asks once more, in place.
  const ask = (question: string, button: string, act: () => Promise<void>) => {
    panel.hidden = false;
    render(
      panel,
      h("p", { class: "small" }, question),
      h(
        "div",
        { class: "lesson-actions" },
        h("button", { class: "chip danger", type: "button", onclick: () => void act().catch(onError) }, button),
        h("button", { class: "chip", type: "button", onclick: () => (panel.hidden = true) }, "Cancel"),
      ),
    );
  };
  const reset = async () => {
    const { password } = await api.adminResetPassword(u.id);
    render(
      panel,
      h("p", { class: "small" }, `New password for ${u.username}. It is shown only now; they can change it in Settings.`),
      h("p", { class: "secret" }, password),
      h("button", { class: "chip", type: "button", onclick: (e: Event) => void copy(password, e.currentTarget as HTMLElement) }, "Copy"),
    );
  };
  return h(
    "li",
    { class: "group" },
    h(
      "div",
      { class: "row-between" },
      h("b", {}, u.username),
      h("span", { class: "muted small" }, lastSeen(u.last_seen_at)),
    ),
    h("p", { class: "muted small" }, `${u.streak}-day streak · ${u.lessons} lesson${u.lessons === 1 ? "" : "s"} learned`),
    h(
      "div",
      { class: "lesson-actions" },
      h("button", { class: "chip", type: "button", onclick: () => ask(`Give ${u.username} a new password? The old one stops working and all their devices are logged out.`, "New password", reset) }, "Reset password"),
      h(
        "button",
        {
          class: "chip danger",
          type: "button",
          onclick: () => ask(`Delete ${u.username} with all their words and progress? This can't be undone.`, `Delete ${u.username}`, async () => (await api.adminDeleteUser(u.id), again())),
        },
        "Delete",
      ),
    ),
    panel,
  );
}

async function copy(text: string, button: HTMLElement) {
  try {
    await navigator.clipboard.writeText(text);
    button.textContent = "Copied";
  } catch {
    button.textContent = "Select and copy it above";
  }
}
