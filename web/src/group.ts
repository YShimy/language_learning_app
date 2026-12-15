// Grouping for the vocab book and the course. Pure, so it can be unit-tested.

import type { UnitSummary, Word } from "./api";

export type Group = "lesson" | "type" | "article" | "strength";

const POS_LABEL: Record<string, string> = {
  noun: "Nouns", verb: "Verbs", adj: "Adjectives", adv: "Adverbs", pron: "Pronouns", num: "Numbers", phrase: "Phrases", other: "Other words",
};
const POS_ORDER = ["noun", "verb", "adj", "adv", "pron", "num", "phrase", "other"];
export const STRENGTH_LABEL = { new: "New", learning: "Learning", strong: "Strong" } as const;

export type Section = { key: string; title: string; words: Word[]; topic?: string };

const lessonNumber = (topic: string | null) => {
  const m = /^Lesson (\d+)/.exec(topic ?? "");
  return m ? Number(m[1]) : Number.POSITIVE_INFINITY;
};

/** Split `words` into ordered, titled sections for the chosen grouping. */
export function group(words: Word[], by: Group): Section[] {
  const buckets = new Map<string, Section>();
  const add = (key: string, title: string, w: Word, topic?: string) => {
    const s = buckets.get(key) ?? { key, title, words: [], topic };
    s.words.push(w);
    buckets.set(key, s);
  };
  for (const w of words) {
    if (by === "lesson") add(w.topic ?? "Other", w.topic ?? "Other", w, w.topic ?? undefined);
    else if (by === "type") add(w.pos ?? "other", POS_LABEL[w.pos ?? "other"] ?? "Other words", w);
    else if (by === "article") add(w.article ?? "none", w.article ? `${w.article}` : "No article", w);
    else add(w.strength, STRENGTH_LABEL[w.strength], w);
  }
  const rank = (s: Section) => {
    if (by === "lesson") return lessonNumber(s.key);
    if (by === "type") return POS_ORDER.indexOf(s.key);
    if (by === "article") return ["der", "die", "das", "none"].indexOf(s.key);
    return ["learning", "new", "strong"].indexOf(s.key);
  };
  return [...buckets.values()].sort((a, b) => rank(a) - rank(b));
}

// Group consecutive lessons by level, then by unit, keeping course order.
export function groupCourse(lessons: UnitSummary[]) {
  const levels: { level: string; units: { title: string; lessons: UnitSummary[] }[] }[] = [];
  for (const l of lessons) {
    const level = l.level ?? "Extra";
    const unit = l.unit_title ?? "Extra lessons";
    let lv = levels.at(-1);
    if (!lv || lv.level !== level) levels.push((lv = { level, units: [] }));
    let un = lv.units.at(-1);
    if (!un || un.title !== unit) lv.units.push((un = { title: unit, lessons: [] }));
    un.lessons.push(l);
  }
  return levels;
}
