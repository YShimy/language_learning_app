// The course: levels, units and lessons in order. A ready lesson can be
// learned, a learned one revised; a checkpoint revises its whole range.

import { api, auth, type UnitSummary } from "./api";
import { h, render } from "./dom";
import { groupCourse } from "./group";
import { learnView } from "./learn";
import { sessionView } from "./session";

const STATUS: Record<UnitSummary["status"], string> = {
  learned: "✓ Learned",
  ready: "New",
  planned: "Not written yet",
  review: "Checkpoint",
};

export async function courseView(view: HTMLElement, onError: (e: unknown) => void) {
  render(view, h("p", { class: "muted center" }, "Loading…"));
  let lessons: UnitSummary[];
  try {
    lessons = await api.units();
  } catch (err) {
    return onError(err);
  }
  const back = () => void courseView(view, onError);
  if (!lessons.length) {
    return render(view, h("h1", {}, "Kurs"), h("p", { class: "muted" }, "No course plan yet."));
  }
  // The lesson you're on: the first not learned, else the last.
  const current = lessons.find((l) => l.status === "ready" || l.status === "planned") ?? lessons.at(-1)!;
  const nextPlanned = lessons.find((l) => l.status === "planned");
  const learned = lessons.filter((l) => l.learned && l.kind === "lesson").length;
  const total = lessons.filter((l) => l.kind === "lesson").length;

  // A checkpoint can only revise what was learned in its range.
  const known = (c: UnitSummary) =>
    lessons.some((l) => l.learned && l.kind === "lesson" && l.position >= (c.review_from ?? 0) && l.position <= (c.review_to ?? 0));

  const row = (l: UnitSummary) => {
    const actions: Node[] = [];
    if (l.status === "ready")
      actions.push(h("button", { class: "chip practise", type: "button", onclick: () => void learnView(view, onError, l.id, back) }, "Learn"));
    if (l.new_words)
      actions.push(
        h("button", { class: "chip practise", type: "button", onclick: () => void learnView(view, onError, l.id, back) }, `Learn ${l.new_words} new word${l.new_words > 1 ? "s" : ""}`),
      );
    if (l.status === "learned" || (l.status === "review" && known(l))) {
      const label = l.kind === "lesson" ? "Revise" : `Revise ${l.review_from}–${l.review_to}`;
      actions.push(h("button", { class: "chip practise", type: "button", onclick: () => sessionView(view, onError, true, back, { lesson: l.position }) }, label));
    }
    if (l.chapter) actions.push(h("a", { class: "chip", href: `#/grammar/${l.chapter}` }, "Grammar"));
    else if (l.practice) actions.push(h("a", { class: "chip", href: `#/grammar-practice/${l.practice}` }, "Grammar"));
    return h(
      "li",
      { class: `lesson ${l.status} ${l.position === current.position ? "current" : ""}` },
      h("span", { class: "lesson-num" }, String(l.position)),
      h(
        "div",
        { class: "lesson-body" },
        h("b", {}, l.title),
        l.grammar ? h("small", {}, l.grammar) : null,
        h(
          "div",
          { class: "lesson-meta" },
          h("span", { class: `chip-s ${l.status}` }, STATUS[l.status]),
          l.words ? h("span", { class: "small muted" }, `${l.words} words`) : null,
        ),
        actions.length ? h("div", { class: "lesson-actions" }, ...actions) : null,
      ),
    );
  };

  render(
    view,
    h("h1", {}, "Kurs"),
    h("p", { class: "muted" }, `${learned} of ${total} lessons learned`),
    nextPlanned && current.status === "planned"
      ? h(
          "div",
          { class: "empty-state" },
          h("p", {}, `Lesson ${nextPlanned.position} isn't written yet.`),
          h(
            "p",
            { class: "small muted" },
            auth.isAdmin ? "Ask your Deutsch chat: “Prepare my next lesson.” It writes the words and grammar straight into the app." : "It will appear here once it is.",
          ),
        )
      : null,
    ...groupCourse(lessons).map((lv) => {
      const open = lv.units.some((u) => u.lessons.includes(current));
      const done = lv.units.flatMap((u) => u.lessons).every((l) => l.learned);
      return h(
        "details",
        { class: "sect level", ...(open ? { open: "" } : {}) },
        h("summary", {}, h("span", {}, lv.level), h("span", { class: "small muted" }, done ? "✓ done" : "")),
        ...lv.units.map((u) => h("section", { class: "unit" }, h("h3", {}, u.title), h("ol", { class: "lessons" }, ...u.lessons.map(row)))),
      );
    }),
  );
  view.querySelector(".lesson.current")?.scrollIntoView({ block: "center" });
}
