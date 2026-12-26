// Learn a unit: meet the new words (with audio and an example), read the
// chapter if there is one, then practise exactly those words. Learning moves
// the words into the review pool, so the normal schedule takes over.

import { api } from "./api";
import { h, icon, render } from "./dom";
import { sessionView } from "./session";
import { canSpeak, speak } from "./speech";

export async function learnView(view: HTMLElement, onError: (e: unknown) => void, unitId: number, onHome: () => void) {
  render(view, h("p", { class: "muted center" }, "Loading…"));
  let unit;
  try {
    unit = await api.unit(unitId);
  } catch (err) {
    return onError(err);
  }
  const start = async () => {
    try {
      await api.learnUnit(unit.id);
      await sessionView(view, onError, true, onHome, { lesson: unit.position });
    } catch (err) {
      onError(err);
    }
  };
  render(
    view,
    h("a", { class: "linklike", href: "#/review", onclick: (e: Event) => { e.preventDefault(); onHome(); } }, "← Back"),
    h("h1", {}, `Lesson ${unit.position}`),
    h("p", { class: "muted" }, unit.title),
    unit.chapter ? h("a", { class: "chapter-link", href: `#/grammar/${unit.chapter}` }, "Read the grammar chapter first") : null,
    // No full chapter: the exercises' page has the rule in brief.
    !unit.chapter && unit.practice ? h("a", { class: "chapter-link", href: `#/grammar-practice/${unit.practice}` }, "Read the rule in brief first") : null,
    unit.preview.length ? null : h("p", {}, "This lesson has no new words. It practises its grammar with words you already know."),
    h(
      "ul",
      { class: "words" },
      ...unit.preview.map((w) => {
        const german = w.article ? `${w.article} ${w.lemma}` : w.lemma;
        return h(
          "li",
          { class: "entry" },
          h(
            "div",
            { class: "entry-top" },
            h("span", { class: `art ${w.article ?? "none"}` }, w.article ?? ""),
            h("div", { class: "lemma" }, h("b", {}, w.lemma), w.plural ? h("small", {}, `Pl. ${w.plural}`) : null),
            canSpeak ? h("button", { class: "icon-btn", type: "button", "aria-label": `Listen to ${german}`, onclick: () => speak(german) }, icon("speaker")) : null,
          ),
          h("div", { class: "entry-tr" }, h("span", {}, w.translation)),
          w.example ? h("p", { class: "small" }, w.example, w.example_translation ? h("span", { class: "muted" }, ` — ${w.example_translation}`) : null) : null,
        );
      }),
    ),
    h("button", { class: "primary", type: "button", onclick: () => void start() }, unit.new_words ? "Learn the new words" : unit.learned ? "Practise again" : "Start learning"),
  );
}
