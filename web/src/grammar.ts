// The grammar book: a list of chapters, and a chapter page rendered from typed
// blocks. Everything is built with h() (textContent), so chapter text from the
// Claude project can't inject markup.

import { api, auth, type Block, type Case, type Chapter } from "./api";
import { h, icon, render } from "./dom";
import { sessionView } from "./session";
import { canSpeak, speak } from "./speech";
import { splitHighlight } from "./highlight";
import { grammarTabs } from "./practice";

const CASE_LABEL: Record<Case, string> = { nom: "Nominativ", akk: "Akkusativ", dat: "Dativ", gen: "Genitiv" };

function caseChip(c: Case) {
  return h("span", { class: `case-chip case-${c}` }, CASE_LABEL[c]);
}

export function blockView(b: Block): Node {
  switch (b.type) {
    case "decision":
      return h(
        "section",
        { class: "gblock when" },
        h("h2", {}, b.title || "How do I know?"),
        h(
          "ol",
          { class: "steps" },
          ...b.steps.map((s) =>
            h(
              "li",
              {},
              s.ask,
              h("span", { class: "ans" }, s.case ? caseChip(s.case) : null, s.case ? " " : null, s.answer),
              s.example ? h("span", { class: "ex" }, s.example) : null,
            ),
          ),
        ),
      );
    case "rule":
      return h(
        "section",
        { class: "gblock" },
        b.title ? h("h3", {}, b.title) : null,
        ...b.text.split(/\n{2,}/).map((p) => h("p", {}, p)),
      );
    case "table":
      return h(
        "section",
        { class: "gblock" },
        b.title ? h("h3", {}, b.title) : null,
        h(
          "div",
          { class: "gtable-wrap" },
          h(
            "table",
            { class: "gtable" },
            h(
              "thead",
              {},
              h(
                "tr",
                {},
                ...b.columns.map((c, i) => {
                  const cs = b.column_cases?.[i];
                  return h("th", { scope: "col", class: cs ? `case-${cs}` : "" }, c);
                }),
              ),
            ),
            h("tbody", {}, ...b.rows.map((r) => h("tr", {}, ...r.map((cell, i) => (i === 0 ? h("th", { scope: "row" }, cell) : h("td", {}, cell)))))),
          ),
        ),
        b.note ? h("p", { class: "small muted" }, b.note) : null,
      );
    case "cue": {
      const label = { mnemonic: "Memory trick", warning: "Careful", tip: "Tip" }[b.kind];
      return h("div", { class: `gblock cue ${b.kind}` }, h("span", { class: "cue-kind" }, label), b.text);
    }
    case "example": {
      const [pre, mid, post] = splitHighlight(b.de, b.highlight);
      return h(
        "div",
        { class: "gexample" },
        h("div", {}, h("div", { class: "de" }, pre, mid ? h("mark", {}, mid) : null, post), h("div", { class: "en" }, b.en)),
        canSpeak ? h("button", { class: "icon-btn", type: "button", "aria-label": "Listen", onclick: () => speak(b.de) }, icon("speaker")) : null,
      );
    }
  }
}

export async function grammarView(view: HTMLElement, onError: (e: unknown) => void) {
  const slug = location.hash.startsWith("#/grammar/") ? decodeURIComponent(location.hash.slice("#/grammar/".length)) : null;
  render(view, h("p", { class: "muted center" }, "Loading…"));
  try {
    if (slug) return chapterPage(view, onError, await api.chapter(slug));
    listPage(view, await api.grammar());
  } catch (err) {
    onError(err);
  }
}

function listPage(view: HTMLElement, chapters: Awaited<ReturnType<typeof api.grammar>>) {
  if (!chapters.length) {
    return render(
      view,
      h("h1", {}, "Grammatik"),
      grammarTabs("book"),
      h(
        "div",
        { class: "empty-state" },
        h("p", {}, "No chapters yet."),
        h("p", { class: "small muted" }, auth.isAdmin ? "Your Claude project writes them. Paste the grammar prompt from docs/grammar-format.md into it, then ask for a chapter." : "They will appear here once they are written."),
      ),
    );
  }
  render(
    view,
    h("h1", {}, "Grammatik"),
    grammarTabs("book"),
    h(
      "ul",
      { class: "chapters" },
      ...chapters.map((c) =>
        h(
          "li",
          {},
          h(
            "a",
            { class: "chapter-card", href: `#/grammar/${c.slug}` },
            h("b", {}, c.title),
            h("span", { class: "small" }, c.summary),
            h("small", {}, [c.lesson ? `Lesson ${c.lesson}` : null, `${c.examples} examples`, c.mistakes ? `${c.mistakes} of your mistakes` : null].filter(Boolean).join(" · ")),
          ),
        ),
      ),
    ),
  );
}

function chapterPage(view: HTMLElement, onError: (e: unknown) => void, c: Chapter) {
  const practise = c.mistakes.length
    ? h(
        "button",
        { class: "primary", type: "button", onclick: () => sessionView(view, onError, true, () => (location.hash = `#/grammar/${c.slug}`), { chapter: c.slug }) },
        `Practise your ${c.mistakes.length} mistakes`,
      )
    : null;
  render(
    view,
    h("a", { class: "linklike", href: "#/grammar-book" }, "← All chapters"),
    h("h1", {}, c.title),
    h("p", { class: "muted" }, c.summary),
    h("section", { class: "gblock when" }, h("h2", {}, "When do I use it?"), h("p", {}, c.when_to_use)),
    ...c.blocks.map(blockView),
    c.mistakes.length
      ? h(
          "section",
          { class: "gblock" },
          h("h3", {}, "Your mistakes here"),
          ...c.mistakes.map((m) => h("p", {}, h("s", {}, m.wrong), " → ", h("b", {}, m.correct), m.rule ? h("span", { class: "small muted" }, ` (${m.rule})`) : null)),
        )
      : null,
    practise,
  );
}
