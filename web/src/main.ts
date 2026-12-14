import "./style.css";
import { ApiError, api, config, setSlowHandler, type Card } from "./api";
import { h, render } from "./dom";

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
    const answer = h(
      "div",
      { class: "answer", hidden: "" },
      h("p", { class: "back" }, card.back),
      card.note ? h("p", { class: "note" }, card.note) : null,
      h(
        "div",
        { class: "grades" },
        ...GRADES.map(({ label, grade }) =>
          h("button", { class: `g${grade}`, onclick: () => submit(card, grade) }, label),
        ),
      ),
    );
    const reveal = h("button", { class: "primary", onclick: () => ((answer.hidden = false), (reveal.hidden = true)) }, "Show answer");
    render(
      view,
      h("p", { class: "muted" }, `${done + 1} / ${total} · ${card.kind === "word" ? "Say it in German" : "Fix the mistake"}`),
      h("p", { class: "front" }, card.front),
      reveal,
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
  );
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
