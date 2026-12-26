// Home: streak, today's goal, the last seven days, and the way into practice.

import { api, type MissionSummary, type Progress } from "./api";
import { h, icon, render } from "./dom";
import { ticker } from "./fx";
import { learnView } from "./learn";
import { ring, sessionView } from "./session";
import { missionLink, suggestedMission } from "./talk";

const DAY = ["S", "M", "T", "W", "T", "F", "S"];

function weekStrip(p: Progress) {
  return h(
    "div",
    { class: "week", role: "img", "aria-label": "Last seven days" },
    ...p.week.map((d, i) => {
      const today = i === p.week.length - 1;
      const state = d.met ? "met" : d.frozen ? "frozen" : today ? "open" : "missed";
      const letter = DAY[new Date(`${d.day}T12:00:00`).getDay()];
      return h("div", { class: `day ${state}` }, h("i", {}, d.met ? "✓" : d.frozen ? "❄" : ""), h("span", {}, letter));
    }),
  );
}

export async function homeView(view: HTMLElement, onError: (e: unknown) => void) {
  render(view, h("p", { class: "muted center" }, "Loading…"));
  let p: Progress;
  try {
    p = await api.progress();
    // "Today" is the phone's day; tell the server once so the goal rolls over at your midnight.
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
    if (tz && tz !== p.timezone) p = await api.setSettings({ timezone: tz });
  } catch (err) {
    return onError(err);
  }

  // A failed lookup must not block practice: units and missions are optional.
  const [units, mission] = await Promise.all([
    api.units().catch(() => []),
    api.missions().then(suggestedMission, (): MissionSummary | undefined => undefined),
  ]);

  const waiting = units.find((u) => u.status === "ready");
  // Nothing learned yet: practice has nothing to ask, so the first lesson is the way in.
  const fresh = !!waiting && !p.due_now && !units.some((u) => u.learned);
  const learn = () => void learnView(view, onError, waiting!.id, () => void homeView(view, onError));

  const change = async (delta: number) => {
    const next = Math.min(100, Math.max(5, p.today.goal + delta));
    if (next === p.today.goal) return;
    try {
      p = await api.setSettings({ daily_goal: next });
    } catch (err) {
      return onError(err);
    }
    show();
  };

  let shown = { streak: 0, done: 0 }; // numbers count up from what was last on screen
  const show = () => {
    const done = p.today.done;
    const streakNum = h("b", { class: "streak-num" }, String(p.streak));
    const doneNum = h("b", {}, String(done));
    render(
      view,
      h("h1", {}, fresh ? "Willkommen!" : "Üben"),
      fresh
        ? h(
            "div",
            { class: "group beam" },
            h("b", {}, `Start with Lesson ${waiting.position}: ${waiting.title}`),
            h("p", { class: "muted small" }, "Meet the new words, then practise them. They come back for review just before you'd forget them. The whole course is under Kurs, and you can start anywhere."),
            h("button", { class: "primary shimmer", type: "button", onclick: learn }, "Start learning"),
          )
        : null,
      h(
        "div",
        { class: "streak-card" },
        h("div", { class: `flame ${p.streak ? "lit" : ""}` }, icon("flame")),
        h("div", {}, streakNum, h("p", { class: "muted" }, "day streak")),
        p.freezes ? h("span", { class: "freeze", title: "Freezes protect your streak when you miss a day" }, `❄ ${p.freezes}`) : null,
      ),
      weekStrip(p),
      h(
        "div",
        { class: "group goal-card" },
        h("div", { class: "ring-wrap" }, ring(Math.min(1, done / p.today.goal)), doneNum),
        h(
          "div",
          { class: "goal-text" },
          h("b", {}, p.today.met ? "Goal reached!" : "Daily goal"),
          h("p", { class: "muted small" }, p.today.met ? "Everything now is a bonus." : `${p.today.goal - done} more answers today`),
          h(
            "div",
            { class: "stepper" },
            h("button", { type: "button", "aria-label": "Lower the goal", onclick: () => change(-5) }, "−"),
            h("b", { class: "goal-num", "aria-live": "polite" }, String(p.today.goal)),
            h("button", { type: "button", "aria-label": "Raise the goal", onclick: () => change(5) }, "+"),
            h("span", { class: "muted small" }, "a day"),
          ),
        ),
      ),
      fresh
        ? null
        : h(
        "button",
        { class: `primary${p.due_now ? " shimmer" : ""}`, onclick: () => sessionView(view, onError, false, () => void homeView(view, onError)) },
        p.due_now ? `Start (${p.due_now} due)` : "Practise",
      ),
      waiting && !fresh
        ? h(
            "div",
            { class: "group new-lesson beam" },
            h("div", {}, h("b", {}, `New: Lesson ${waiting.position}`), h("p", { class: "muted small" }, waiting.words ? `${waiting.title} · ${waiting.words} new words` : waiting.title)),
            h("button", { class: "secondary", type: "button", onclick: learn }, "Learn"),
          )
        : null,
      mission
        ? h(
            "div",
            { class: "group new-lesson" },
            h("div", {}, h("b", {}, "Conversation mission"), h("p", { class: "muted small" }, `${mission.title} · Lesson ${mission.lesson}`)),
            h("a", { class: "button secondary", href: missionLink(mission.slug) }, "Talk"),
          )
        : null,
      p.best_streak > p.streak ? h("p", { class: "muted small center" }, `Best streak: ${p.best_streak} days`) : null,
    );
    ticker(streakNum, p.streak, shown.streak);
    ticker(doneNum, done, shown.done);
    shown = { streak: p.streak, done };
  };
  show();
}
