// The vocab book: every word, grouped the way you want to revise it.

import { api, type Word } from "./api";
import { h, icon, render } from "./dom";
import { canSpeak, speak } from "./speech";
import { sessionView } from "./session";
import { STRENGTH_LABEL, group, type Group } from "./group";

type Filter = "all" | "starred" | "difficult";

const GROUPS: { id: Group; label: string }[] = [
  { id: "lesson", label: "Lesson" },
  { id: "type", label: "Type" },
  { id: "article", label: "Article" },
  { id: "strength", label: "Strength" },
];
const FILTERS: { id: Filter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "starred", label: "★ Starred" },
  { id: "difficult", label: "Difficult" },
];
function germanLabel(w: Word) {
  return w.article ? `${w.article} ${w.lemma}` : w.lemma;
}

function entry(w: Word, onStar: (w: Word, el: HTMLButtonElement) => void) {
  const star = h("button", { class: `star ${w.starred ? "on" : ""}`, type: "button", "aria-label": w.starred ? "Remove star" : "Star this word", "aria-pressed": String(w.starred) }, w.starred ? "★" : "☆");
  star.addEventListener("click", () => onStar(w, star));
  return h(
    "li",
    { class: "entry" },
    h(
      "div",
      { class: "entry-top" },
      h("span", { class: `art ${w.article ?? "none"}` }, w.article ?? ""),
      h("div", { class: "lemma" }, h("b", {}, w.lemma), w.plural ? h("small", {}, `die ${w.plural}`) : null),
      canSpeak ? h("button", { class: "icon-btn", type: "button", "aria-label": `Listen to ${germanLabel(w)}`, onclick: () => speak(germanLabel(w)) }, icon("speaker")) : null,
      star,
    ),
    h("div", { class: "entry-tr" }, h("span", {}, w.translation), h("span", { class: `chip-s ${w.strength}` }, STRENGTH_LABEL[w.strength]), w.difficult ? h("span", { class: "chip-s hard" }, "Difficult") : null),
    w.example ? h("p", { class: "entry-ex" }, w.example, w.example_translation ? h("small", {}, w.example_translation) : null) : null,
  );
}

export async function vocabView(view: HTMLElement, onError: (e: unknown) => void) {
  render(view, h("p", { class: "muted center" }, "Loading…"));
  let words: Word[];
  try {
    words = await api.words();
  } catch (err) {
    return onError(err);
  }
  let by: Group = "lesson";
  let filter: Filter = "all";
  let query = "";
  const list = h("div", { class: "sections" });
  const summary = h("p", { class: "muted small" });
  const search = h("input", { type: "search", placeholder: "Search German or English", "aria-label": "Search words" });

  const onStar = async (w: Word, el: HTMLButtonElement) => {
    const next = !w.starred;
    w.starred = next; // optimistic
    el.classList.toggle("on", next);
    el.textContent = next ? "★" : "☆";
    el.setAttribute("aria-pressed", String(next));
    try {
      await api.starWord(w.id, next);
    } catch (err) {
      w.starred = !next;
      onError(err);
    }
  };

  const draw = () => {
    const q = query.trim().toLowerCase();
    const shown = words.filter(
      (w) =>
        (filter === "all" || (filter === "starred" ? w.starred : w.difficult)) &&
        (!q || w.lemma.toLowerCase().includes(q) || w.translation.toLowerCase().includes(q)),
    );
    summary.textContent = `${shown.length} of ${words.length} words · ${words.filter((w) => w.starred).length} starred · ${words.filter((w) => w.difficult).length} difficult`;
    if (!shown.length) return render(list, h("p", { class: "muted" }, q || filter !== "all" ? "No words match." : "No words yet. Learn a lesson in Kurs and its words appear here."));
    render(
      list,
      ...group(shown, by).map((s) => {
        const body = h("ul", { class: "entries" }, ...s.words.map((w) => entry(w, onStar)));
        const sect = h("details", { class: "sect" }, h("summary", {}, h("span", {}, s.title), h("span", { class: "count-s" }, String(s.words.length))), body);
        // Searching or filtering shows the matches; otherwise sections start closed so the list is a table of contents.
        if (q || filter !== "all") sect.setAttribute("open", "");
        if (by === "lesson" && s.topic) {
          const topic = s.topic;
          body.before(h("button", { class: "chip practise", type: "button", onclick: () => sessionView(view, onError, true, () => void vocabView(view, onError), { topic }) }, "Practise this lesson"));
        }
        return sect;
      }),
    );
  };

  const segmented = <T extends string>(items: { id: T; label: string }[], current: () => T, set: (v: T) => void, label: string) => {
    const row = h("div", { class: "segmented", role: "group", "aria-label": label });
    const paint = () => render(row, ...items.map((i) => h("button", { type: "button", class: i.id === current() ? "active" : "", "aria-pressed": String(i.id === current()), onclick: () => { set(i.id); paint(); draw(); } }, i.label)));
    paint();
    return row;
  };

  search.addEventListener("input", () => {
    query = search.value;
    draw();
  });
  render(
    view,
    h("h1", {}, "Wörter"),
    summary,
    h("label", { class: "search" }, icon("search"), search),
    segmented(GROUPS, () => by, (v) => (by = v), "Group by"),
    segmented(FILTERS, () => filter, (v) => (filter = v), "Show"),
    list,
  );
  draw();
}
