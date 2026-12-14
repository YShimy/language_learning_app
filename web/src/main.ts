import "./style.css";
import { ApiError, api, config, setSlowHandler, type Card, type Stats } from "./api";
import { h, icon, render, svg } from "./dom";
import { canListen, canSpeak, listen, matches, speak } from "./speech";

const view = document.getElementById("view")!;

const status = h("div", { class: "status", hidden: "" }, "Waking the server, this can take up to a minute…");
document.body.prepend(status);
setSlowHandler((slow) => (status.hidden = !slow));

function showError(err: unknown) {
  const msg = err instanceof ApiError ? err.message : String(err);
  render(
    view,
    h("div", { class: "notice" }, h("p", { class: "error" }, msg), h("a", { class: "button", href: "#/settings" }, "Open settings")),
  );
}

// --- Review ------------------------------------------------------------------

// SM-2 grades: below 3 counts as failed and the card comes back tomorrow.
const GRADES = [
  { label: "Again", grade: 1 },
  { label: "Hard", grade: 3 },
  { label: "Good", grade: 4 },
  { label: "Easy", grade: 5 },
];

// Colours the leading der/die/das of a word card's answer.
function answerLine(card: Card) {
  const m = card.kind === "word" ? /^(der|die|das)\s+(.*)$/s.exec(card.back) : null;
  if (!m) return h("p", { class: "back-text" }, card.back);
  return h("p", { class: "back-text" }, h("span", { class: `art ${m[1]}` }, m[1]), ` ${m[2]}`);
}

// Today screen: what's due, what's stored, and the way into a review session.
async function reviewView() {
  render(view, h("p", { class: "muted center" }, "Loading…"));
  let stats: Stats;
  try {
    stats = await api.stats();
  } catch (err) {
    return showError(err);
  }
  const today = new Date().toLocaleDateString("de-DE", { weekday: "long", day: "numeric", month: "long" });
  const due = stats.due_now;
  const start = h(
    "button",
    { class: "tile big", onclick: () => (due ? sessionView() : reviewView()) },
    h("div", { class: "ring-wrap" }, ring(due ? 0 : 1), h("b", {}, String(due))),
    h("div", { class: "tile-text" }, h("b", {}, due ? "Due today" : "All done"), h("span", {}, due ? "words and mistakes" : "Nothing due right now")),
    h("span", { class: "go" }, icon(due ? "play" : "refresh"), due ? "Start" : "Refresh"),
  );
  render(
    view,
    h("div", { class: "greet" }, h("p", { class: "muted" }, today), h("h1", {}, "Hallo!")),
    h(
      "div",
      { class: "bento" },
      start,
      h("a", { class: "tile mint", href: "#/words" }, h("b", { class: "num" }, String(stats.words)), h("span", {}, "words")),
      h("div", { class: "tile rose" }, h("b", { class: "num" }, String(stats.mistakes)), h("span", {}, "mistakes")),
      h("a", { class: "tile plain", href: "#/import" }, icon("import"), h("span", {}, "Import a lesson")),
      h("a", { class: "tile plain", href: "#/words" }, icon("book"), h("span", {}, "Browse words")),
    ),
  );
}

async function sessionView() {
  render(view, h("p", { class: "muted center" }, "Loading…"));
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
        h(
          "div",
          { class: "stage enter-a" },
          h(
            "div",
            { class: "flip" },
            h(
              "div",
              { class: "face" },
              h("p", { class: "front-text" }, "Fertig!"),
              h("p", { class: "muted" }, `${done} ${done === 1 ? "card" : "cards"} reviewed.`),
            ),
          ),
        ),
        h("button", { class: "primary", onclick: () => reviewView() }, "Back to today"),
      );
      return;
    }
    const spoken = card.kind === "word" ? card.back.split(",")[0] : card.back;
    const flip = h("div", { class: "flip" });
    const heardLine = h("p", { class: "heard" });
    flip.append(
      h(
        "div",
        { class: "face" },
        h("p", { class: "kind" }, card.kind === "word" ? "Say it in German" : "Fix the mistake"),
        h("p", { class: "front-text" }, card.front),
        heardLine,
      ),
      h(
        "div",
        { class: "face back" },
        h("p", { class: "kind" }, card.front),
        answerLine(card),
        card.note ? h("p", { class: "note" }, card.note) : null,
        canSpeak ? h("button", { class: "chip", onclick: () => speak(spoken) }, icon("speaker"), "Listen") : null,
      ),
    );
    const grades = h(
      "div",
      { class: "grades", hidden: "" },
      ...GRADES.map(({ label, grade }) => h("button", { class: `g${grade}`, onclick: () => submit(card, grade) }, label)),
    );
    const showAnswer = () => {
      flip.classList.add("flipped");
      grades.hidden = false;
      actions.hidden = true;
    };
    const sayIt = canListen
      ? h(
          "button",
          {
            class: "secondary",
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
                setTimeout(showAnswer, 700);
              } catch (err) {
                render(heardLine, h("span", { class: "error" }, String((err as Error).message)));
              }
            },
          },
          icon("mic"),
          "Say it",
        )
      : null;
    const actions = h("div", { class: "actions" }, h("button", { class: "primary", onclick: showAnswer }, "Show answer"), sayIt);
    render(
      view,
      h(
        "div",
        { class: "session-head" },
        h("button", { class: "icon-button", "aria-label": "Back to today", onclick: () => reviewView() }, icon("back")),
        h("div", { class: "bar" }, h("i", { style: `width:${Math.round((done / total) * 100)}%` })),
        h("span", { class: "pos" }, `${done + 1} / ${total}`),
      ),
      h("div", { class: `stage ${done % 2 ? "enter-a" : "enter-b"}` }, flip),
      actions,
      grades,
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

// Progress ring, 0..1 filled. Drawn with SVG so it can animate.
function ring(fraction: number) {
  const r = 30;
  const c = 2 * Math.PI * r;
  const track = svg("circle", { cx: "38", cy: "38", r: String(r), class: "ring-track" });
  const fill = svg("circle", {
    cx: "38",
    cy: "38",
    r: String(r),
    class: "ring-fill",
    "stroke-dasharray": c.toFixed(1),
    "stroke-dashoffset": c.toFixed(1),
    transform: "rotate(-90 38 38)",
  });
  requestAnimationFrame(() => requestAnimationFrame(() => fill.setAttribute("stroke-dashoffset", (c * (1 - fraction)).toFixed(1))));
  return svg("svg", { class: "ring", viewBox: "0 0 76 76", "aria-hidden": "true" }, track, fill);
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

const ARTICLE_CLASS: Record<string, string> = { der: "der", die: "die", das: "das" };

async function wordsView() {
  const list = h("ul", { class: "words" });
  const count = h("span", { class: "count" });
  const search = h("input", { type: "search", placeholder: "Search German or English", "aria-label": "Search words" });
  const load = async () => {
    try {
      const words = await api.words(search.value);
      render(
        list,
        ...words.map((w, i) =>
          h(
            "li",
            { style: `animation-delay:${Math.min(i, 12) * 35}ms` },
            h("span", { class: `art ${w.article ? (ARTICLE_CLASS[w.article] ?? "") : "none"}` }, w.article ?? ""),
            h("div", { class: "lemma" }, h("b", {}, w.lemma), w.plural ? h("small", {}, `die ${w.plural}`) : null),
            h("span", { class: "tr" }, w.translation),
          ),
        ),
      );
      count.textContent = words.length ? String(words.length) : "";
      if (!words.length) render(list, h("li", { class: "muted" }, search.value ? "No matches." : "No words yet."));
    } catch (err) {
      showError(err);
    }
  };
  let timer: number | undefined;
  search.addEventListener("input", () => {
    clearTimeout(timer);
    timer = window.setTimeout(load, 250);
  });
  render(view, h("h1", {}, "Wörter ", count), h("label", { class: "search" }, icon("search"), search), list);
  await load();
}

// --- Settings ----------------------------------------------------------------

function settingsView() {
  const url = h("input", { type: "url", value: config.apiUrl });
  const key = h("input", { type: "password", value: config.apiKey, autocomplete: "off" });
  const out = h("p", { class: "small" });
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
    h("h1", {}, "Settings"),
    h(
      "section",
      { class: "group" },
      h("label", { class: "field" }, "API URL", url),
      h("label", { class: "field" }, "API key", key),
      h("button", { class: "primary", onclick: save }, "Save and test"),
      out,
      h("p", { class: "muted small" }, "The key is stored only on this device."),
    ),
    reminderSection(),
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
  const hourField = h("label", { class: "field", hidden: "" }, "Remind me at", hour);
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
  "#/import": importView,
  "#/words": wordsView,
  "#/settings": settingsView,
};

function route() {
  const hash = config.apiKey ? location.hash || "#/review" : "#/settings";
  if (location.hash !== hash) history.replaceState(null, "", hash);
  const tabs = [...document.querySelectorAll<HTMLAnchorElement>(".tabs a")];
  tabs.forEach((a) => a.classList.toggle("active", a.getAttribute("href") === hash));
  document.querySelector<HTMLElement>(".tabs")!.style.setProperty("--tab", String(Math.max(0, tabs.findIndex((a) => a.getAttribute("href") === hash))));
  (routes[hash] ?? reviewView)();
}

window.addEventListener("hashchange", route);
route();
