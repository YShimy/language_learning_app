// The practice session: a queue of exercises served by the API, answered here,
// and graded back to the API one exercise at a time (first attempt only).

import { api, type SessionScope, type Exercise, type ExerciseResult, type ExerciseType, type ItemRef, type Progress } from "./api";
import { checkGrammar, checkSentence, checkTyped, type Outcome } from "./check";
import { h, icon, render, svg } from "./dom";
import { celebrateOnce, pop, shake } from "./fx";
import { canSpeak, prefetch, SLOW, speak } from "./speech";

type ItemOutcome = { item: ItemRef; outcome: Outcome };
type Finish = (outcomes: ItemOutcome[]) => void;

const INSTRUCTION: Record<ExerciseType, string> = {
  choose_de_en: "Choose the meaning",
  choose_en_de: "Choose the German",
  listen_choose: "Listen and choose",
  listen_type: "Listen and type",
  pick_article: "Which article?",
  fill_choose: "Choose the missing word",
  fill_type: "Type the missing word",
  type_german: "Type it in German",
  reorder: "Put the sentence in order",
  match_pairs: "Match the pairs",
  fix_choose: "Which sentence is correct?",
  fix_type: "Fix the mistake",
  translate: "Say it in German",
};

// --- Small pieces --------------------------------------------------------------

/** German text with a leading der/die/das coloured. */
function germanText(text: string, cls: string) {
  const m = /^(der|die|das)\s+(.*)$/s.exec(text);
  return m ? h("p", { class: cls }, h("span", { class: `art ${m[1]}` }, m[1]), ` ${m[2]}`) : h("p", { class: cls }, text);
}

function audioButtons(text: string) {
  if (!canSpeak) return null;
  return h(
    "div",
    { class: "audio" },
    h("button", { class: "chip", type: "button", onclick: () => speak(text) }, icon("speaker"), "Listen"),
    h("button", { class: "chip", type: "button", onclick: () => speak(text, SLOW) }, "Slow"),
  );
}

function promptCard(ex: Exercise, ...extra: (Node | null)[]) {
  const listening = ex.type === "listen_choose" || ex.type === "listen_type";
  const isGerman = ex.type === "choose_de_en" || ex.type === "pick_article";
  return h(
    "div",
    { class: "prompt" },
    h("p", { class: "kind" }, INSTRUCTION[ex.type]),
    listening ? null : isGerman ? germanText(ex.prompt, "front-text") : h("p", { class: ex.prompt.length > 28 ? "front-text long" : "front-text" }, ex.prompt),
    ex.hint ? h("p", { class: "muted hint" }, ex.hint) : null,
    ex.audio && (listening || ex.type === "choose_de_en") ? audioButtons(ex.audio) : null,
    ...extra,
  );
}

function marked(expected: string, marks: boolean[]) {
  const out = h("span", { class: "answer-text" });
  [...expected].forEach((c, i) => out.append(marks[i] ? h("mark", {}, c) : c));
  return out;
}

type FeedbackArgs = {
  outcome: Outcome;
  correct?: Node | string | null;
  typed?: string;
  heard?: string | null; // the German that was only spoken until now
  note?: string | null;
  explanation?: string | null;
  chapter?: { slug: string; title: string } | null;
  audio?: string | null;
  override?: () => void;
  onContinue: () => void;
};

// Opened from a chapter's own practice, the hash already names that chapter, so
// following the link would fire no hashchange. Fire it by hand.
const reopen = () => setTimeout(() => window.dispatchEvent(new HashChangeEvent("hashchange")), 0);

function feedback(a: FeedbackArgs) {
  const title = { correct: "Richtig!", near: "Fast richtig!", wrong: "Nicht ganz" }[a.outcome];
  const cont = h("button", { class: "primary", type: "button", onclick: a.onContinue }, "Weiter");
  const panel = h(
    "div",
    { class: `feedback ${a.outcome}`, role: "status" },
    h("b", {}, title),
    a.typed !== undefined && a.outcome !== "correct" ? h("p", { class: "small" }, `You wrote: ${a.typed || "nothing"}`) : null,
    a.correct && a.outcome !== "correct" ? h("p", { class: "answer" }, "Correct: ", a.correct) : null,
    a.heard ? h("p", { class: "small" }, `You heard: ${a.heard}`) : null,
    a.note ? h("p", { class: "small" }, a.note) : null,
    a.explanation ? h("p", { class: "small rule" }, a.explanation) : null,
    a.audio ? audioButtons(a.audio) : null,
    a.chapter && a.outcome !== "correct"
      ? h("a", { class: "chapter-link", href: `#/grammar/${a.chapter.slug}`, onclick: reopen }, `Read: ${a.chapter.title}`)
      : null,
    a.override && a.outcome === "wrong"
      ? h("button", { class: "linklike", type: "button", onclick: a.override }, "I was right")
      : null,
    cont,
  );
  requestAnimationFrame(() => {
    pop(panel);
    cont.focus({ preventScroll: true });
    panel.scrollIntoView({ block: "nearest", behavior: "smooth" });
  });
  return panel;
}

// --- Exercise bodies -----------------------------------------------------------

const isDrill = (ex: Exercise) => ex.items[0]?.kind === "drill";
// Hearing the finished sentence is part of a grammar exercise; word cards have their own audio.
const audioAfter = (ex: Exercise) => (isDrill(ex) ? ex.audio : null);

function verdictFor(ex: Exercise, typed: string) {
  if (!isDrill(ex)) return checkTyped(typed, ex.answer, ex.accept);
  return checkGrammar(typed, ex.answer, ex.accept, { umlautsCount: ex.type !== "translate", mistake: ex.type === "fix_type" ? ex.prompt : undefined });
}

function choiceBody(ex: Exercise, finish: Finish) {
  const item = ex.items[0];
  const fb = h("div", {});
  const buttons = ex.options.map((opt) => {
    const cls = ex.type === "pick_article" ? `opt art-${opt}` : "opt";
    return h("button", { class: cls, type: "button", onclick: () => pick(opt) }, opt);
  });
  const pick = (opt: string) => {
    const outcome: Outcome = opt === ex.answer ? "correct" : "wrong";
    buttons.forEach((b) => {
      b.setAttribute("disabled", "");
      if (b.textContent === ex.answer) b.classList.add("right");
      else if (b.textContent === opt) {
        b.classList.add("bad");
        shake(b);
      }
    });
    render(fb, feedback({ outcome, correct: ex.answer, heard: ex.type === "listen_choose" ? ex.audio : null, explanation: ex.explanation, chapter: ex.chapter, audio: audioAfter(ex), onContinue: () => finish([{ item, outcome }]) }));
  };
  return h("div", { class: "body" }, h("div", { class: "opts" }, ...buttons), fb);
}

function typedBody(ex: Exercise, finish: Finish) {
  const item = ex.items[0];
  const input = h("input", {
    type: "text",
    autocapitalize: "none",
    autocorrect: "off",
    spellcheck: "false",
    autocomplete: "off",
    enterkeyhint: "done",
    "aria-label": "Your answer",
  });
  // Correcting a sentence should not mean retyping it.
  if (isDrill(ex) && ex.type === "fix_type") input.value = ex.prompt;
  const insert = (c: string) => {
    const start = input.selectionStart ?? input.value.length;
    input.setRangeText(c, start, input.selectionEnd ?? start, "end");
    input.focus();
  };
  const chars = h(
    "div",
    { class: "chars" },
    ...["ä", "ö", "ü", "ß"].map((c) =>
      // pointerdown + preventDefault keeps the keyboard open while inserting.
      h("button", { class: "char", type: "button", "aria-label": c, onpointerdown: (e: Event) => e.preventDefault(), onclick: () => insert(c) }, c),
    ),
  );
  const fb = h("div", {});
  const check = h("button", { class: "primary", type: "button", onclick: () => submit() }, "Check");
  const submit = () => {
    if (input.hasAttribute("readonly")) return;
    const typed = input.value;
    const v = verdictFor(ex, typed);
    input.setAttribute("readonly", "");
    chars.hidden = true;
    check.hidden = true;
    render(
      fb,
      feedback({
        outcome: v.outcome,
        typed,
        correct: marked(v.expected, v.marks),
        note: v.note,
        explanation: ex.explanation,
        chapter: ex.chapter,
        audio: audioAfter(ex),
        override: () => finish([{ item, outcome: "correct" }]),
        onContinue: () => finish([{ item, outcome: v.outcome }]),
      }),
    );
  };
  input.addEventListener("keydown", (e) => {
    if ((e as KeyboardEvent).key === "Enter") submit();
  });
  requestAnimationFrame(() => input.focus({ preventScroll: true }));
  return h("div", { class: "body" }, input, chars, check, fb);
}

function reorderBody(ex: Exercise, finish: Finish) {
  const item = ex.items[0];
  const placed: number[] = [];
  const line = h("div", { class: "tiles line", "aria-label": "Your sentence" });
  // The final . or ? stays put at the end, so the sentence's shape is clear.
  const ending = ex.ending ? h("span", { class: "ending", "aria-label": ex.ending === "?" ? "question mark" : "full stop" }, ex.ending) : null;
  const bank = h("div", { class: "tiles" });
  const fb = h("div", {});
  const check = h("button", { class: "primary", type: "button", onclick: () => submit() }, "Check");
  check.setAttribute("disabled", "");
  const tileEls = ex.tiles.map((t, i) => ({ t, i, el: h("button", { class: "tile", type: "button" }, t) }));
  const draw = () => {
    render(line, ...placed.map((i) => tileEls[i].el), ending);
    render(bank, ...tileEls.filter((_, i) => !placed.includes(i)).map((x) => x.el));
    if (placed.length === tileEls.length) check.removeAttribute("disabled");
    else check.setAttribute("disabled", "");
  };
  tileEls.forEach((x, i) =>
    x.el.addEventListener("click", () => {
      if (check.hidden) return;
      const at = placed.indexOf(i);
      if (at >= 0) placed.splice(at, 1);
      else placed.push(i);
      draw();
    }),
  );
  const submit = () => {
    const words = placed.map((i) => tileEls[i].t);
    if (ex.ending && words.length) words[words.length - 1] += ex.ending;
    const v = checkSentence(words, ex.answer, ex.accept);
    check.hidden = true;
    render(fb, feedback({ outcome: v.outcome, correct: ex.answer, explanation: ex.explanation, chapter: ex.chapter, audio: audioAfter(ex), onContinue: () => finish([{ item, outcome: v.outcome }]) }));
  };
  draw();
  return h("div", { class: "body" }, line, bank, check, fb);
}

function matchBody(ex: Exercise, finish: Finish) {
  const shuffle = <T,>(a: T[]) => [...a].sort(() => Math.random() - 0.5);
  const missed = new Set<number>();
  const matched = new Set<number>();
  let selected: number | null = null;
  const left = ex.pairs.map((p, i) => ({ i, el: h("button", { class: "opt", type: "button" }, p.left) }));
  const right = ex.pairs.map((p, i) => ({ i, el: h("button", { class: "opt", type: "button" }, p.right) }));
  const fb = h("div", {});
  const settle = () => {
    if (matched.size < ex.pairs.length) return;
    const outcomes: ItemOutcome[] = ex.pairs.map((p, i) => ({ item: p.item, outcome: missed.has(i) ? "wrong" : "correct" }));
    const wrong = missed.size;
    render(
      fb,
      feedback({
        outcome: wrong ? "near" : "correct",
        note: wrong ? `${wrong} of ${ex.pairs.length} needed a second try.` : null,
        correct: "",
        onContinue: () => finish(outcomes),
      }),
    );
  };
  left.forEach(({ i, el }) =>
    el.addEventListener("click", () => {
      if (matched.has(i)) return;
      selected = i;
      left.forEach((l) => l.el.classList.toggle("sel", l.i === i));
    }),
  );
  right.forEach(({ i, el }) =>
    el.addEventListener("click", () => {
      if (selected === null || matched.has(i)) return;
      if (selected === i) {
        matched.add(i);
        for (const side of [left, right]) {
          const b = side.find((x) => x.i === i)!.el;
          b.classList.remove("sel");
          b.classList.add("right");
          b.setAttribute("disabled", "");
        }
        selected = null;
        settle();
      } else {
        missed.add(selected);
        missed.add(i);
        el.classList.add("bad");
        shake(el);
        setTimeout(() => el.classList.remove("bad"), 450);
      }
    }),
  );
  return h(
    "div",
    { class: "body" },
    h("div", { class: "match" }, h("div", { class: "opts" }, ...shuffle(left).map((x) => x.el)), h("div", { class: "opts" }, ...shuffle(right).map((x) => x.el))),
    fb,
  );
}

function bodyFor(ex: Exercise, finish: Finish) {
  switch (ex.type) {
    case "type_german":
    case "listen_type":
    case "fill_type":
    case "fix_type":
    case "translate":
      return typedBody(ex, finish);
    case "reorder":
      return reorderBody(ex, finish);
    case "match_pairs":
      return matchBody(ex, finish);
    default:
      return choiceBody(ex, finish);
  }
}

// --- Progress ring -------------------------------------------------------------

export function ring(fraction: number) {
  const r = 30;
  const c = 2 * Math.PI * r;
  const track = svg("circle", { cx: "38", cy: "38", r: String(r), class: "ring-track" });
  const fill = svg("circle", {
    cx: "38", cy: "38", r: String(r), class: "ring-fill",
    "stroke-dasharray": c.toFixed(1), "stroke-dashoffset": c.toFixed(1), transform: "rotate(-90 38 38)",
  });
  requestAnimationFrame(() => requestAnimationFrame(() => fill.setAttribute("stroke-dashoffset", (c * (1 - fraction)).toFixed(1))));
  return svg("svg", { class: "ring", viewBox: "0 0 76 76", "aria-hidden": "true" }, track, fill);
}

// --- Runner --------------------------------------------------------------------

type Entry = { ex: Exercise; retry: boolean };

export async function sessionView(
  view: HTMLElement,
  onError: (e: unknown) => void,
  extra = false,
  onHome?: () => void,
  scope: SessionScope = {},
) {
  render(view, h("p", { class: "muted center" }, "Loading…"));
  let data;
  try {
    const scoped = !!(scope.topic || scope.chapter || scope.lesson || scope.drill);
    data = await api.session(extra || scoped, scope.limit ?? 20, scope);
  } catch (err) {
    return onError(err);
  }
  const queue: Entry[] = data.exercises.map((ex) => ({ ex, retry: false }));
  // Listening clips are fetched ahead, so they play the moment their card shows.
  prefetch(data.exercises.filter((ex) => ex.audio && ex.type.startsWith("listen")).map((ex) => ex.audio!));
  let total = queue.length;
  let done = 0;
  const tally = { correct: 0, near: 0, wrong: 0 };
  let unsent: ExerciseResult[] = [];
  let latest: Progress | null = null;

  const head = () =>
    h(
      "div",
      { class: "review-head" },
      h("div", { class: "ring-wrap" }, ring(total ? done / total : 1), h("b", {}, String(done))),
      h("div", {}, h("h1", {}, done ? "Weiter so!" : "Los geht's"), h("p", { class: "muted" }, `${total - done} left`)),
    );

  const flush = async () => {
    if (!unsent.length) return;
    const batch = unsent;
    unsent = [];
    try {
      latest = (await api.results(batch)).progress;
    } catch (err) {
      unsent = [...batch, ...unsent]; // keep it for the next try; never lose a grade
      throw err;
    }
  };

  const finishScreen = async () => {
    try {
      await flush();
    } catch (err) {
      return onError(err);
    }
    if (latest?.today.met) celebrateOnce(new Date().toDateString());
    const none = total === 0;
    // Asked for one lesson or topic and got nothing: "all caught up" would be wrong.
    const nothingHere = none && !!(scope.lesson || scope.topic || scope.chapter || scope.drill);
    const goalLine = latest
      ? latest.today.met
        ? `Daily goal reached (${latest.today.done}/${latest.today.goal}). ${latest.streak}-day streak.`
        : `${latest.today.goal - latest.today.done} more answers to reach today's goal (${latest.today.done}/${latest.today.goal}).`
      : null;
    render(
      view,
      h("div", { class: "review-head" }, h("div", { class: "ring-wrap" }, ring(1), h("b", {}, "✓")), h("div", {}, h("h1", {}, none ? "Alles erledigt" : "Fertig!"), h("p", { class: "muted" }, nothingHere ? "Nothing to practise here yet" : none ? "Nothing due right now" : `${tally.correct + tally.near} right, ${tally.wrong} to practise`))),
      h(
        "div",
        { class: "result" },
        h("p", {}, nothingHere ? "Learn a lesson in Kurs first, then its words and grammar are asked here." : none ? "You're all caught up. You can still practise your shakiest words." : scope.drill ? "Gut gemacht! What you got wrong is asked first from tomorrow." : "Gut gemacht! Failed items come back tomorrow."),
        goalLine ? h("p", { class: latest?.today.met ? "ok" : "muted" }, goalLine) : null,
      ),
      h("button", { class: "primary", onclick: () => sessionView(view, onError, true, onHome, scope) }, "Keep going"),
      onHome ? h("button", { class: "secondary", onclick: onHome }, scope.drill ? "Back to grammar" : "Home") : h("button", { class: "secondary", onclick: () => sessionView(view, onError, false) }, icon("refresh"), "Check again"),
    );
  };

  const next = () => {
    const entry = queue.shift();
    if (!entry) return void finishScreen();
    const finish: Finish = async (outcomes) => {
      if (!entry.retry) {
        for (const o of outcomes) {
          tally[o.outcome]++;
          unsent.push({ ...o.item, exercise_type: entry.ex.type, outcome: o.outcome, production: entry.ex.production });
        }
        // A wrong answer comes back once at the end of the session (not graded again).
        if (entry.ex.type !== "match_pairs" && outcomes.some((o) => o.outcome === "wrong")) {
          queue.push({ ex: entry.ex, retry: true });
          total++;
        }
        try {
          await flush();
        } catch {
          /* kept in `unsent`; retried with the next answer and at the end */
        }
      }
      done++;
      next();
    };
    if (entry.ex.audio && (entry.ex.type === "listen_choose" || entry.ex.type === "listen_type")) speak(entry.ex.audio);
    render(
      view,
      head(),
      h("div", { class: `stage-card ${done % 2 ? "enter-a" : "enter-b"}` }, entry.retry ? h("p", { class: "kind retry" }, "Try again") : null, promptCard(entry.ex), bodyFor(entry.ex, finish)),
    );
  };
  next();
}
