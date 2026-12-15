import { describe, expect, it } from "vitest";
import type { Word } from "./api";
import { group } from "./group";

const w = (over: Partial<Word>): Word => ({
  id: 1, article: null, lemma: "x", plural: null, translation: "x", example: null, example_translation: null,
  cloze: null, pos: "noun", topic: null, starred: false, strength: "new", lapses: 0, difficult: false, ...over,
});

describe("group", () => {
  it("orders lessons numerically, not alphabetically, and puts untagged words last", () => {
    const words = [
      w({ id: 1, topic: "Lesson 10: Regular verbs" }),
      w({ id: 2, topic: "Lesson 2: Numbers 0-20" }),
      w({ id: 3, topic: null }),
      w({ id: 4, topic: "Lesson 2: Numbers 0-20" }),
    ];
    const sections = group(words, "lesson");
    expect(sections.map((s) => s.title)).toEqual(["Lesson 2: Numbers 0-20", "Lesson 10: Regular verbs", "Other"]);
    expect(sections[0].words.map((x) => x.id)).toEqual([2, 4]);
    expect(sections[0].topic).toBe("Lesson 2: Numbers 0-20");
  });

  it("groups by word type in a fixed order", () => {
    const sections = group([w({ pos: "verb" }), w({ pos: "noun" }), w({ pos: null })], "type");
    expect(sections.map((s) => s.title)).toEqual(["Nouns", "Verbs", "Other words"]);
  });

  it("groups by article, with der/die/das first", () => {
    const sections = group([w({ article: null }), w({ article: "das" }), w({ article: "der" })], "article");
    expect(sections.map((s) => s.title)).toEqual(["der", "das", "No article"]);
  });

  it("puts the words that need work first when grouping by strength", () => {
    const sections = group([w({ strength: "strong" }), w({ strength: "new" }), w({ strength: "learning" })], "strength");
    expect(sections.map((s) => s.title)).toEqual(["Learning", "New", "Strong"]);
  });
});
