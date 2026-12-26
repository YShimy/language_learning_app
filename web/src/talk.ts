// Conversation practice (Sprechen tab): role-play missions done with Claude in
// voice mode, a timed say-it-aloud drill, and listening dialogues. Everything
// here is opened by choice; the drill and the dialogues never count towards the
// daily goal or appear in the daily session.

import { api, auth, type AloudAnswer, type AloudItem, type AloudRating, type Dialogue, type DialogueSummary, type Mission, type MissionSummary } from "./api";
import { h, icon, render } from "./dom";
import { ring } from "./session";
import { canSpeak, NORMAL, SLOW, speak, speakLines, stopSpeaking } from "./speech";

const MISSION = "#/talk/mission/";
const ALOUD = "#/talk/aloud";
const LISTEN = "#/talk/listen";

type OnError = (e: unknown) => void;

export const missionLink = (slug: string) => MISSION + slug;

/** Of the open missions never done, the latest lesson's: that is the grammar in progress. */
export function suggestedMission(missions: MissionSummary[]): MissionSummary | undefined {
  return missions.filter((m) => m.unlocked && !m.times_done).at(-1);
}

// Speech and timers must not outlive the screen that started them.
let cleanup: () => void = () => {};
function onLeave(fn: () => void) {
  cleanup();
  const run = () => {
    window.removeEventListener("hashchange", run);
    cleanup = () => {};
    fn();
  };
  cleanup = run;
  window.addEventListener("hashchange", run);
}

function talkTabs(active: "missions" | "aloud" | "listen") {
  const tab = (id: typeof active, href: string, label: string) =>
    h("a", { href, class: id === active ? "active" : "", ...(id === active ? { "aria-current": "page" } : {}) }, label);
  return h("nav", { class: "segmented", "aria-label": "Conversation practice" }, tab("missions", "#/talk", "Missions"), tab("aloud", ALOUD, "Say it aloud"), tab("listen", LISTEN, "Listening"));
}

export async function talkView(view: HTMLElement, onError: OnError) {
  const hash = location.hash;
  const tail = (prefix: string) => decodeURIComponent(hash.slice(prefix.length));
  if (hash === ALOUD) return aloudStart(view, onError);
  render(view, h("p", { class: "muted center" }, "Loading…"));
  const show = <T,>(load: Promise<T>, page: (data: T) => void) =>
    load.then(
      // The answer may arrive after the learner has moved on.
      (data) => void (location.hash === hash && page(data)),
      (err) => void (location.hash === hash && onError(err)),
    );
  if (hash.startsWith(MISSION)) return show(api.mission(tail(MISSION)), (m) => missionPage(view, onError, m));
  if (hash.startsWith(`${LISTEN}/`)) return show(api.dialogue(tail(`${LISTEN}/`)), (d) => dialoguePage(view, d));
  if (hash === LISTEN) return show(api.dialogues(), (ds) => dialogueList(view, ds));
  return show(api.missions(), (ms) => missionList(view, ms));
}

const chip = (cls: string, label: string) => h("span", { class: `chip-s ${cls}` }, label);

function cardList(items: { href: string; title: string; note: string; chip: Node }[]) {
  return h(
    "ul",
    { class: "chapters" },
    ...items.map((i) => h("li", {}, h("a", { class: "chapter-card", href: i.href }, h("div", { class: "topic-top" }, h("b", {}, i.title), i.chip), h("small", {}, i.note)))),
  );
}

// --- Missions --------------------------------------------------------------------

function missionList(view: HTMLElement, missions: MissionSummary[]) {
  const next = suggestedMission(missions);
  const done = missions.filter((m) => m.times_done).length;
  render(
    view,
    h("h1", {}, "Sprechen"),
    talkTabs("missions"),
    next
      ? h(
          "div",
          { class: "group" },
          h("b", {}, `Next: ${next.title}`),
          h("p", { class: "muted small" }, auth.isAdmin ? "A spoken role-play with Claude in voice mode. Your mistakes come back here for review." : "A spoken role-play with an AI app in voice mode, such as ChatGPT or Claude."),
          h("a", { class: "button primary", href: missionLink(next.slug) }, "Open the mission"),
        )
      : null,
    missions.length ? h("p", { class: "muted" }, `${done} of ${missions.length} missions done`) : h("div", { class: "empty-state" }, h("p", {}, "No missions yet.")),
    cardList(
      missions.map((m) => ({
        href: missionLink(m.slug),
        title: m.title,
        note: [`Lesson ${m.lesson}`, m.goals_reached !== null ? `${m.goals_reached} of ${m.goals_total} goals last time` : null].filter(Boolean).join(" · "),
        chip: m.times_done ? chip("strong", "✓ Done") : m.unlocked ? chip("new", "Open") : chip("new", "Later"),
      })),
    ),
  );
}

/** Only the owner's Claude is connected to this app; others report back by hand. */
function missionSteps(): string[] {
  if (auth.isAdmin)
    return [
      "Copy the mission and send it in a Claude chat.",
      "Tap the voice button in the same chat and start talking. Set the voice language to German in Claude's settings first.",
      "Say “Stopp” to end. Claude then saves your mistakes here.",
    ];
  return [
    "Copy the mission and send it in a new chat in ChatGPT, Claude or another AI app with a voice mode.",
    "Start voice mode in the same chat and talk.",
    "Say “Stopp” to end. It lists your goals and mistakes. To review the mistakes here, copy them into Settings → Import a lesson report.",
    "Come back and tap “I've done it”.",
  ];
}

function missionPage(view: HTMLElement, onError: OnError, m: Mission) {
  const copied = h("p", { class: "small", role: "status" });
  const text = h("textarea", { rows: "8", readonly: "", "aria-label": "Mission text" });
  text.value = m.prompt;
  const details = h("details", { class: "server" }, h("summary", {}, "Show the mission text"), text);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(m.prompt);
      render(copied, h("span", { class: "ok" }, auth.isAdmin ? "Copied. Now paste it into a Claude chat." : "Copied. Now paste it into a new chat."));
    } catch {
      details.open = true;
      text.select();
      render(copied, h("span", { class: "error" }, "Couldn't copy it. Select the text below and copy it yourself."));
    }
  };
  const markDone = async () => {
    try {
      await api.missionDone(m.slug);
      location.hash = "#/talk";
    } catch (err) {
      onError(err);
    }
  };
  render(
    view,
    h("a", { class: "linklike", href: "#/talk" }, "← All missions"),
    h("h1", {}, m.title),
    h("p", { class: "muted small" }, `Lesson ${m.lesson}`),
    h("p", {}, m.situation),
    h("section", { class: "gblock when" }, h("h2", {}, "Your goals"), h("ol", { class: "steps" }, ...m.goals.map((g) => h("li", {}, g)))),
    h(
      "section",
      { class: "gblock" },
      h("h3", {}, "Useful phrases"),
      ...m.phrases.map((p) =>
        h(
          "div",
          { class: "gexample" },
          h("div", {}, h("div", { class: "de" }, p.de), h("div", { class: "en" }, p.en)),
          canSpeak ? h("button", { class: "icon-btn", type: "button", "aria-label": `Listen to ${p.de}`, onclick: () => speak(p.de) }, icon("speaker")) : null,
        ),
      ),
    ),
    h(
      "section",
      { class: "group" },
      h("b", {}, auth.isAdmin ? "Do it with Claude" : "Do it with your AI app"),
      h("ol", { class: "steps" }, ...missionSteps().map((s) => h("li", {}, s))),
      h("button", { class: "primary", type: "button", onclick: () => void copy() }, "Copy the mission"),
      copied,
      auth.isAdmin ? null : h("a", { class: "button secondary", href: "https://chatgpt.com/", target: "_blank", rel: "noopener" }, "Open ChatGPT"),
      h("a", { class: "button secondary", href: "https://claude.ai/new", target: "_blank", rel: "noopener" }, "Open Claude"),
      details,
    ),
    m.feedback ? h("section", { class: "gblock cue" }, h("span", { class: "cue-kind" }, "Last time"), m.feedback) : null,
    auth.isAdmin
      ? h("button", { class: "linklike", type: "button", onclick: () => void markDone() }, "Mark as done myself")
      : h("button", { class: "secondary", type: "button", onclick: () => void markDone() }, "I've done it"),
  );
}

// --- Say it aloud ------------------------------------------------------------------

const ROUND = 10;

function aloudStart(view: HTMLElement, onError: OnError) {
  render(
    view,
    h("h1", {}, "Sprechen"),
    talkTabs("aloud"),
    h(
      "div",
      { class: "group" },
      h("b", {}, "Say it before the time runs out"),
      h("p", { class: "muted small" }, "You see an English sentence. Say it in German, out loud. Then you hear the answer and grade yourself. Your voice is not recorded."),
      h("button", { class: "primary", type: "button", onclick: () => void aloudRound(view, onError) }, `Start (${ROUND} sentences)`),
    ),
    h("p", { class: "muted small" }, "Extra practice: it doesn't change your daily reviews or your goal."),
  );
}

async function aloudRound(view: HTMLElement, onError: OnError) {
  // Said inside the tap: iPhones only allow later speech once a tap has started some.
  speak("Los geht's!");
  render(view, h("p", { class: "muted center" }, "Loading…"));
  let left = false;
  let ticker: ReturnType<typeof setInterval> | undefined;
  onLeave(() => {
    left = true;
    clearInterval(ticker);
    stopSpeaking();
  });
  let items: AloudItem[];
  try {
    items = await api.aloud(ROUND);
  } catch (err) {
    return left ? undefined : onError(err);
  }
  if (left) return;

  const queue = items.map((item) => ({ item, retry: false }));
  const tally: Record<AloudRating, number> = { said: 0, almost: 0, missed: 0 };
  let total = queue.length;
  let done = 0;
  let unsent: AloudAnswer[] = [];
  const flush = async () => {
    if (!unsent.length) return;
    const batch = unsent;
    unsent = [];
    try {
      await api.aloudAnswers(batch);
    } catch (err) {
      unsent = [...batch, ...unsent]; // retried with the next answer and at the end
      throw err;
    }
  };

  const finish = async () => {
    try {
      await flush();
    } catch (err) {
      return left ? undefined : onError(err);
    }
    if (left) return;
    render(
      view,
      h(
        "div",
        { class: "review-head" },
        h("div", { class: "ring-wrap" }, ring(1), h("b", {}, "✓")),
        h("div", {}, h("h1", {}, items.length ? "Fertig!" : "Nothing to say yet"), h("p", { class: "muted" }, items.length ? `${tally.said} said, ${tally.almost} almost, ${tally.missed} missed` : "Learn a lesson first.")),
      ),
      items.length ? h("div", { class: "result" }, h("p", {}, "What you didn't get comes first in your next round.")) : null,
      items.length ? h("button", { class: "primary", type: "button", onclick: () => void aloudRound(view, onError) }, "Another round") : null,
      h("button", { class: "secondary", type: "button", onclick: () => aloudStart(view, onError) }, "Back"),
    );
  };

  const next = () => {
    const entry = queue.shift();
    if (!entry) return void finish();
    const { item, retry } = entry;
    let remaining = item.seconds;
    const count = h("b", { class: "countdown", role: "timer" }, String(remaining));
    const bar = h("i", {});
    bar.style.animationDuration = `${item.seconds}s`;
    const timer = h("div", { class: "timer" }, h("div", { class: "timer-track", "aria-hidden": "true" }, bar), count);
    const foot = h("div", { class: "body" });

    const rate = (rating: AloudRating) => {
      stopSpeaking();
      if (!retry) {
        tally[rating]++;
        unsent.push({ kind: item.kind, id: item.id, rating });
        if (rating === "missed") {
          queue.push({ item, retry: true }); // once more at the end, not recorded again
          total++;
        }
        void flush().catch(() => undefined);
      }
      done++;
      next();
    };
    const reveal = () => {
      clearInterval(ticker);
      timer.hidden = true;
      speak(item.answer);
      render(
        foot,
        h("div", { class: "prompt" }, h("p", { class: "front-text long" }, item.answer), canSpeak ? h("div", { class: "audio" }, h("button", { class: "chip", type: "button", onclick: () => speak(item.answer) }, icon("speaker"), "Again")) : null),
        h("p", { class: "muted center" }, "Did you say it in time?"),
        h(
          "div",
          { class: "ratings" },
          h("button", { class: "g1", type: "button", onclick: () => rate("missed") }, "No"),
          h("button", { class: "g3", type: "button", onclick: () => rate("almost") }, "Almost"),
          h("button", { class: "g4", type: "button", onclick: () => rate("said") }, "Yes"),
        ),
      );
    };
    render(foot, h("button", { class: "primary", type: "button", onclick: reveal }, "Show the answer"));
    render(
      view,
      h(
        "div",
        { class: "review-head" },
        h("div", { class: "ring-wrap" }, ring(total ? done / total : 1), h("b", {}, String(done))),
        h("div", {}, h("h1", {}, "Say it in German"), h("p", { class: "muted" }, retry ? "One more try" : `${total - done} left`)),
      ),
      h("div", { class: `stage-card ${done % 2 ? "enter-a" : "enter-b"}` }, h("div", { class: "prompt" }, h("p", { class: "front-text long" }, item.prompt), timer), foot),
    );
    clearInterval(ticker);
    ticker = setInterval(() => {
      remaining--;
      count.textContent = String(remaining);
      if (remaining <= 0) reveal();
    }, 1000);
  };
  next();
}

// --- Listening ---------------------------------------------------------------------

function dialogueList(view: HTMLElement, dialogues: DialogueSummary[]) {
  render(
    view,
    h("h1", {}, "Sprechen"),
    talkTabs("listen"),
    h("p", { class: "muted" }, "Read the questions, listen at natural speed, answer, then check the transcript. Extra practice: it doesn't count towards your daily goal."),
    dialogues.length ? null : h("div", { class: "empty-state" }, h("p", {}, "No dialogues yet.")),
    cardList(
      dialogues.map((d) => ({
        href: `${LISTEN}/${d.slug}`,
        title: d.title,
        note: `Lesson ${d.lesson}`,
        chip: d.times_done
          ? chip(d.last_correct === d.questions_total ? "strong" : "learning", `${d.last_correct} of ${d.questions_total}`)
          : chip("new", d.unlocked ? "New" : "Later"),
      })),
    ),
  );
}

function dialoguePage(view: HTMLElement, d: Dialogue) {
  let stop: (() => void) | null = null;
  const genders = d.speakers.map((s) => s.voice);
  const names = d.speakers.map((s) => h("span", { class: "speaker" }, s.name));
  const lineEls: HTMLElement[] = [];
  const buttons: HTMLButtonElement[] = [];

  const halt = () => {
    stop?.();
    stop = null;
    [...names, ...lineEls].forEach((el) => el.classList.remove("on"));
    render(buttons[0], icon("speaker"), "Play");
  };
  const play = (rate: number) => {
    const wasPlaying = stop !== null;
    halt();
    if (wasPlaying && rate === NORMAL) return; // the main button is Stop while playing
    render(buttons[0], "Stop");
    stop = speakLines(
      d.lines,
      genders,
      rate,
      (i) => {
        names.forEach((n, s) => n.classList.toggle("on", s === d.lines[i].speaker));
        lineEls.forEach((el, n) => el.classList.toggle("on", n === i));
      },
      halt,
    );
  };
  buttons.push(h("button", { class: "primary", type: "button", onclick: () => play(NORMAL) }), h("button", { class: "secondary", type: "button", onclick: () => play(SLOW) }, "Play slowly"));
  onLeave(halt);
  halt();

  const picked: (string | null)[] = d.questions.map(() => null);
  const check = h("button", { class: "primary", type: "button", disabled: "", onclick: () => void submit() }, "Check my answers");
  const after = h("div", { class: "body" });
  const optionEls = d.questions.map((q, qi) =>
    q.options.map((o) =>
      h(
        "button",
        {
          class: "opt",
          type: "button",
          "aria-pressed": "false",
          onclick: () => {
            picked[qi] = o;
            optionEls[qi].forEach((el) => {
              const on = el.textContent === o;
              el.classList.toggle("sel", on);
              el.setAttribute("aria-pressed", String(on));
            });
            if (picked.every((p) => p !== null)) check.removeAttribute("disabled");
          },
        },
        o,
      ),
    ),
  );
  const why = d.questions.map((q) => h("p", { class: "small muted", hidden: "" }, q.explanation));

  const submit = async () => {
    const correct = d.questions.filter((q, i) => picked[i] === q.answer).length;
    optionEls.forEach((els, qi) =>
      els.forEach((el) => {
        el.setAttribute("disabled", "");
        el.classList.remove("sel");
        if (el.textContent === d.questions[qi].answer) el.classList.add("right");
        else if (el.textContent === picked[qi]) el.classList.add("bad");
      }),
    );
    why.forEach((p) => (p.hidden = false));
    check.hidden = true;
    lineEls.push(
      ...d.lines.map((l) =>
        h(
          "div",
          { class: "gexample line" },
          h("div", {}, h("small", { class: "muted" }, d.speakers[l.speaker].name), h("div", { class: "de" }, l.de), h("div", { class: "en" }, l.en)),
          canSpeak
            ? h("button", { class: "icon-btn", type: "button", "aria-label": `Listen to ${l.de}`, onclick: () => { halt(); stop = speakLines([l], genders, NORMAL, () => undefined, halt); } }, icon("speaker"))
            : null,
        ),
      ),
    );
    const saved = h("p", { class: "error", role: "status" });
    render(
      after,
      h("div", { class: "result", role: "status" }, h("b", {}, `${correct} of ${d.questions.length} right`), h("p", { class: "muted small" }, "Play it once more and follow the transcript."), saved),
      h("section", { class: "gblock" }, h("h3", {}, "Transcript"), ...lineEls),
      h("a", { class: "button secondary", href: LISTEN }, "All dialogues"),
    );
    after.scrollIntoView({ block: "start", behavior: "smooth" });
    try {
      await api.dialogueResult(d.slug, correct);
    } catch {
      render(saved, "Your score couldn't be saved.");
    }
  };

  render(
    view,
    h("a", { class: "linklike", href: LISTEN }, "← All dialogues"),
    h("h1", {}, d.title),
    h("p", { class: "muted" }, d.setting),
    canSpeak
      ? h("div", { class: "group player" }, h("div", { class: "speakers" }, ...names), ...buttons)
      : h("p", { class: "error" }, "This browser can't read text aloud, so you can't listen here."),
    ...d.questions.map((q, i) => h("section", { class: "question" }, h("b", {}, `${i + 1}. ${q.question}`), h("div", { class: "opts" }, ...optionEls[i]), why[i])),
    check,
    after,
  );
}
