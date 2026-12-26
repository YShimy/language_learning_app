// Grammar practice: every grammar topic with how well it sits, a page per topic
// with the rule in brief, and practice rounds on one topic or on all of them.

import { api, type DrillTopic, type DrillTopicSummary } from "./api";
import { h, render } from "./dom";
import { blockView } from "./grammar";
import { sessionView } from "./session";

const PREFIX = "#/grammar-practice/";
const MAX_MIXED = 30;

export function grammarTabs(active: "practice" | "book") {
  const tab = (id: typeof active, href: string, label: string) =>
    h("a", { href, class: id === active ? "active" : "", ...(id === active ? { "aria-current": "page" } : {}) }, label);
  return h("nav", { class: "segmented", "aria-label": "Grammar" }, tab("practice", "#/grammar", "Practice"), tab("book", "#/grammar-book", "Book"));
}

type Status = { cls: string; label: string };

export function topicStatus(t: DrillTopicSummary): Status {
  if (!t.seen) return { cls: "new", label: "Not started" };
  if (t.solid) return { cls: "strong", label: "Solid" };
  return { cls: "learning", label: "Learning" };
}

function meter(t: DrillTopicSummary) {
  const bar = h("i", {});
  bar.style.width = `${Math.round((100 * t.right) / t.total)}%`;
  return h("div", { class: `meter ${t.solid ? "solid" : ""}`, role: "img", "aria-label": `${t.right} of ${t.total} right` }, bar);
}

export async function practiceView(view: HTMLElement, onError: (e: unknown) => void) {
  const slug = location.hash.startsWith(PREFIX) ? decodeURIComponent(location.hash.slice(PREFIX.length)) : null;
  render(view, h("p", { class: "muted center" }, "Loading…"));
  try {
    if (slug) topicPage(view, onError, await api.drillTopic(slug));
    else topicList(view, onError, await api.drillTopics());
  } catch (err) {
    onError(err);
  }
}

function topicList(view: HTMLElement, onError: (e: unknown) => void, topics: DrillTopicSummary[]) {
  const open = topics.filter((t) => t.unlocked);
  const solid = open.filter((t) => t.solid).length;
  const back = () => void practiceView(view, onError);
  const mixed = () => sessionView(view, onError, true, back, { drill: "mixed", limit: Math.min(MAX_MIXED, Math.max(10, open.length)) });
  render(
    view,
    h("h1", {}, "Grammatik"),
    grammarTabs("practice"),
    open.length
      ? h(
          "div",
          { class: "group" },
          h("b", {}, `${solid} of ${open.length} topics solid`),
          h("p", { class: "muted small" }, "A mixed round asks about every topic, weakest first, so you have to spot the rule yourself."),
          h("button", { class: "primary", type: "button", onclick: mixed }, "Mixed practice"),
        )
      : h("div", { class: "empty-state" }, h("p", {}, topics.length ? "Mixed practice opens once you've learned a lesson with grammar. You can already look at any topic below." : "No grammar topics yet.")),
    h(
      "ul",
      { class: "chapters" },
      ...topics.map((t) => {
        const s = topicStatus(t);
        return h(
          "li",
          {},
          h(
            "a",
            { class: "chapter-card", href: PREFIX + t.slug },
            h("div", { class: "topic-top" }, h("b", {}, t.title), h("span", { class: `chip-s ${s.cls}` }, s.label)),
            meter(t),
            h("small", {}, [t.lesson ? `Lesson ${t.lesson}` : null, `${t.right} of ${t.total} right`, t.due ? `${t.due} to repeat` : null].filter(Boolean).join(" · ")),
          ),
        );
      }),
    ),
  );
}

function topicPage(view: HTMLElement, onError: (e: unknown) => void, t: DrillTopic) {
  const back = () => void practiceView(view, onError);
  const s = topicStatus(t);
  render(
    view,
    h("a", { class: "linklike", href: "#/grammar" }, "← All topics"),
    h("h1", {}, t.title),
    h("p", { class: "muted" }, t.summary),
    h(
      "div",
      { class: "group" },
      h("div", { class: "topic-top" }, h("b", {}, `${t.right} of ${t.total} right`), h("span", { class: `chip-s ${s.cls}` }, s.label)),
      meter(t),
      h("button", { class: "primary", type: "button", onclick: () => sessionView(view, onError, true, back, { drill: t.slug, limit: 12 }) }, t.seen ? "Practise again" : "Start practice"),
    ),
    ...t.blocks.map(blockView),
    t.chapter ? h("a", { class: "chapter-link", href: `#/grammar/${t.chapter.slug}` }, `Read the chapter: ${t.chapter.title}`) : null,
  );
}
