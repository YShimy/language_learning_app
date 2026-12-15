import { describe, expect, it } from "vitest";
import { checkSentence, checkTyped, distance, fold, normalize } from "./check";

const outcome = (typed: string, expected: string, accept: string[] = []) => checkTyped(typed, expected, accept).outcome;

describe("normalize and fold", () => {
  it("ignores case and punctuation but keeps umlauts", () => {
    expect(normalize("  Wie geht's?  ")).toBe("wie gehts");
    expect(normalize("Väter")).toBe("väter");
  });
  it("folds umlauts, eszett and digraphs the same way on both sides", () => {
    expect(fold("Väter")).toBe(fold("Vaeter"));
    expect(fold("Väter")).toBe(fold("Vater"));
    expect(fold("Straße")).toBe(fold("Strasse"));
    expect(fold("müde")).toBe(fold("muede"));
  });
});

describe("distance", () => {
  it("counts a swapped pair as one edit", () => {
    expect(distance("recieve", "receive")).toBe(1);
    expect(distance("haus", "hause")).toBe(1);
    expect(distance("abc", "xyz")).toBe(3);
  });
});

describe("checkTyped", () => {
  it("accepts an exact answer, ignoring case and punctuation", () => {
    expect(outcome("der vater", "der Vater")).toBe("correct");
    expect(outcome("Ich bin müde", "Ich bin müde.")).toBe("correct");
  });
  it("accepts a missing umlaut but marks it near", () => {
    const v = checkTyped("Ich bin mude", "Ich bin müde.");
    expect(v.outcome).toBe("near");
    expect(v.note).toMatch(/umlaut/i);
    expect(v.marks.some(Boolean)).toBe(true);
  });
  it("accepts ae/oe/ue for umlauts", () => {
    expect(outcome("die Maenner", "die Männer")).toBe("near");
  });
  it("accepts a one-letter typo in a short word and two in a long one", () => {
    expect(outcome("der Vatre", "der Vater")).toBe("near");
    expect(outcome("der Vatr", "der Vater")).toBe("near");
    expect(outcome("Ich fahre nach Brelin", "Ich fahre nach Berlin")).toBe("near");
    expect(outcome("Ich fahe nach Berln", "Ich fahre nach Berlin")).toBe("near");
  });
  it("rejects a different word", () => {
    expect(outcome("der Bruder", "der Vater")).toBe("wrong");
    expect(outcome("", "der Vater")).toBe("wrong");
  });
  it("never accepts a wrong or missing article", () => {
    expect(outcome("die Vater", "der Vater")).toBe("wrong");
    expect(outcome("Vater", "der Vater")).toBe("wrong");
    expect(checkTyped("Vater", "der Vater").note).toMatch(/article/i);
  });
  it("accepts any listed alternative", () => {
    expect(outcome("eine", "ein / eine", ["ein", "eine"])).toBe("correct");
    expect(outcome("kien", "kein / keine", ["kein", "keine"])).toBe("near");
  });
  it("does not accept a nonsense short answer as a typo", () => {
    expect(outcome("ab", "du")).toBe("wrong");
    expect(outcome("es", "er")).toBe("wrong");
    expect(outcome("da", "du")).toBe("wrong");
    expect(outcome("Ich fahe nach Brln", "Ich fahre nach Berlin")).toBe("wrong");
  });
});

describe("checkSentence", () => {
  it("judges the order of tiles only", () => {
    expect(checkSentence(["Ich", "habe", "einen", "Bruder."], "Ich habe einen Bruder.").outcome).toBe("correct");
    expect(checkSentence(["Bruder.", "Ich", "habe", "einen"], "Ich habe einen Bruder.").outcome).toBe("wrong");
  });
});
