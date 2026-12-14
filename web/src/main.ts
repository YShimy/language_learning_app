import "./style.css";
import { ApiError, api, config, setSlowHandler, type Card } from "./api";
import { h, render } from "./dom";
import { canListen, canSpeak, listen, matches, speak } from "./speech";

const view = document.getElementById("view")!;

const status = h("div", { class: "status", hidden: "" }, "Waking the server, this can take up to a minute…");
document.body.prepend(status);
setSlowHandler((slow) => (status.hidden = !slow));

function showError(err: unknown) {
  const msg = err instanceof ApiError ? err.message : String(err);
  render(view, h("p", { class: "error" }, msg), h("a", { href: "#/settings" }, "Open settings"));
}

// --- Review ------------------------------------------------------------------

// SM-2 grades: below 3 counts as failed and the card comes back tomorrow.
const GRADES = [
  { label: "Again", grade: 1 },
  { label: "Hard", grade: 3 },
  { label: "Good", grade: 4 },
  { label: "Easy", grade: 5 },
];

async function reviewView() {
  render(view, h("p", { class: "muted" }, "Loading…"));
  let cards: Card[];
  try {
    cards = await api.due();
  } catch (err) {
    return showError(err);
  }
  let done = 0;
  const total = cards.length;

  const next = () => {
    const card = cards.shift();
    if (!card) {
      render(
        view,
        h("h2", {}, total ? "Fertig! 🎉" : "Nothing due"),
        h("p", {}, total ? `${done} cards reviewed.` : "Import a lesson summary to add words."),
        h("button", { onclick: () => reviewView() }, "Check again"),
      );
      return;
    }
    const spoken = card.kind === "word" ? card.back.split(",")[0] : card.back;
    const answer = h(
      "div",
      { class: "answer", hidden: "" },
      h("p", { class: "back" }, card.back),
      canSpeak ? h("button", { class: "small", onclick: () => speak(spoken) }, "🔊 Listen") : null,
      card.note ? h("p", { class: "note" }, card.note) : null,
      h(
        "div",
        { class: "grades" },
        ...GRADES.map(({ label, grade }) =>
          h("button", { class: `g${grade}`, onclick: () => submit(card, grade) }, label),
        ),
      ),
    );
    const heardLine = h("p", { class: "heard" });
    const showAnswer = () => {
      answer.hidden = false;
      reveal.hidden = true;
      if (sayIt) sayIt.hidden = true;
    };
    const reveal = h("button", { class: "primary", onclick: showAnswer }, "Show answer");
    const sayIt = canListen
      ? h(
          "button",
          {
            onclick: async () => {
              render(heardLine, h("span", { class: "muted" }, "Listening…"));
              try {
                const heard = await listen();
                const ok = matches(heard, card.back, card.kind);
                render(
                  heardLine,
                  h("span", { class: ok ? "ok" : "error" }, ok ? "✓ " : "✗ "),
                  heard[0] ? `“${heard[0]}”` : "Nothing heard",
                );
                showAnswer();
              } catch (err) {
                render(heardLine, h("span", { class: "error" }, String((err as Error).message)));
              }
            },
          },
          "🎤 Say it",
        )
      : null;
    render(
      view,
      h("p", { class: "muted" }, `${done + 1} / ${total} · ${card.kind === "word" ? "Say it in German" : "Fix the mistake"}`),
      h("p", { class: "front" }, card.front),
      heardLine,
      reveal,
      sayIt,
      answer,
    );
  };

  const submit = async (card: Card, grade: number) => {
    try {
      await api.grade(card, grade);
    } catch (err) {
      return showError(err);
    }
    done++;
    next();
  };

  next();
}

// --- Import ------------------------------------------------------------------

function importView() {
  const input = h("textarea", {
    rows: "12",
    placeholder: "Paste a lesson report with WORTSCHATZ and FEHLER sections…",
  });
  const out = h("div");
  const run = async () => {
    if (!input.value.trim()) return;
    try {
      const r = await api.importText(input.value);
      render(
        out,
        h(
          "p",
          { class: "ok" },
          `Words: ${r.words_created} new, ${r.words_updated} updated. Mistakes: ${r.mistakes_created} new, ${r.mistakes_seen_again} seen again.`,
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
    h("h2", {}, "Import"),
    h(
      "p",
      { class: "muted" },
      "Format: “der Vater, die Väter = father | example” under WORTSCHATZ, “wrong -> correct -> rule” under FEHLER.",
    ),
    input,
    h("button", { class: "primary", onclick: run }, "Import"),
    out,
  );
}

// --- Words -------------------------------------------------------------------

const ARTICLE_CLASS: Record<string, string> = { der: "der", die: "die", das: "das" };

async function wordsView() {
  const list = h("ul", { class: "words" });
  const search = h("input", { type: "search", placeholder: "Search German or English" });
  const load = async () => {
    try {
      const words = await api.words(search.value);
      render(
        list,
        ...words.map((w) =>
          h(
            "li",
            {},
            w.article ? h("span", { class: `art ${ARTICLE_CLASS[w.article] ?? ""}` }, w.article) : null,
            h("b", {}, ` ${w.lemma}`),
            w.plural ? h("span", { class: "muted" }, `, die ${w.plural}`) : null,
            h("span", {}, ` — ${w.translation}`),
          ),
        ),
      );
      if (!words.length) render(list, h("li", { class: "muted" }, "No words yet."));
    } catch (err) {
      showError(err);
    }
  };
  let timer: number | undefined;
  search.addEventListener("input", () => {
    clearTimeout(timer);
    timer = window.setTimeout(load, 250);
  });
  render(view, h("h2", {}, "Wortschatz"), search, list);
  await load();
}

// --- Settings ----------------------------------------------------------------

function settingsView() {
  const url = h("input", { type: "url", value: config.apiUrl });
  const key = h("input", { type: "password", value: config.apiKey, autocomplete: "off" });
  const out = h("p");
  const save = async () => {
    config.save(url.value.trim(), key.value.trim());
    try {
      const s = await api.stats();
      render(out, h("span", { class: "ok" }, `Connected. ${s.words} words, ${s.mistakes} mistakes, ${s.due_now} due now.`));
    } catch (err) {
      render(out, h("span", { class: "error" }, err instanceof ApiError ? err.message : String(err)));
    }
  };
  render(
    view,
    h("h2", {}, "Settings"),
    h("label", {}, "API URL", url),
    h("label", {}, "API key", key),
    h("button", { class: "primary", onclick: save }, "Save and test"),
    out,
    h("p", { class: "muted" }, "The key is stored only on this device."),
    reminderSection(),
  );
}

function reminderSection() {
  const section = h("section", {}, h("h3", {}, "Daily reminder"));
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
    section.append(
      h("p", { class: "muted" }, "Not available here. On iPhone, add the app to the Home Screen first, then open it from there."),
    );
    return section;
  }
  const hour = h("select", {});
  for (let i = 0; i < 24; i++) hour.append(h("option", { value: String(i) }, `${String(i).padStart(2, "0")}:00`));
  hour.value = localStorage.getItem("deutsch.reminderHour") ?? "19";
  const out = h("p");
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
  section.append(
    h("label", {}, "Remind me at", hour),
    h("button", { class: "primary", onclick: enable }, "Turn on / update"),
    h("button", { onclick: disable }, "Turn off"),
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
  "#/import": importView,
  "#/words": wordsView,
  "#/settings": settingsView,
};

function route() {
  const hash = config.apiKey ? location.hash || "#/review" : "#/settings";
  if (location.hash !== hash) history.replaceState(null, "", hash);
  document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("active", a.getAttribute("href") === hash));
  (routes[hash] ?? reviewView)();
}

window.addEventListener("hashchange", route);
route();
