// Checks a typed answer against the expected German.
//
// Rules (from the learner): small typos and missing umlauts still pass, but
// the mistake is always shown. A wrong or missing article never passes: the
// article is the thing being learned.
//
//   correct  exact, ignoring case and punctuation
//   near     right word with a typo or without its umlauts (shown, still accepted)
//   wrong    anything else, or a wrong/missing article

export type Outcome = "correct" | "near" | "wrong";
export type Verdict = {
  outcome: Outcome;
  expected: string; // the accepted form that matched best
  note: string | null;
  // One flag per character of `expected`: true where the typed text differs.
  marks: boolean[];
};

const ARTICLES = ["der", "die", "das"];

/** Lower case, no punctuation, single spaces. Keeps umlauts and ß. */
export function normalize(s: string): string {
  return s
    .toLowerCase()
    .normalize("NFC")
    .replace(/[^\p{L}\p{N}\s]/gu, "")
    .replace(/\s+/g, " ")
    .trim();
}

/** Normalised, with umlauts dropped: ä/ae -> a, ö/oe -> o, ü/ue -> u, ß -> ss. */
export function fold(s: string): string {
  return normalize(s)
    .replace(/ß/g, "ss")
    .replace(/ä/g, "a")
    .replace(/ö/g, "o")
    .replace(/ü/g, "u")
    .replace(/ae/g, "a")
    .replace(/oe/g, "o")
    .replace(/ue/g, "u");
}

/** Optimal string alignment distance: insert, delete, substitute, swap neighbours. */
export function distance(a: string, b: string): number {
  const d: number[][] = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array(b.length).fill(0)]);
  for (let j = 0; j <= b.length; j++) d[0][j] = j;
  for (let i = 1; i <= a.length; i++) {
    for (let j = 1; j <= b.length; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) {
        d[i][j] = Math.min(d[i][j], d[i - 2][j - 2] + 1);
      }
    }
  }
  return d[a.length][b.length];
}

/** Which characters of `expected` are not matched by `typed` (longest common subsequence). */
export function diffMarks(typed: string, expected: string): boolean[] {
  const t = typed.toLowerCase();
  const e = expected.toLowerCase();
  const n = t.length;
  const m = e.length;
  const lcs: number[][] = Array.from({ length: n + 1 }, () => Array(m + 1).fill(0));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      lcs[i][j] = t[i] === e[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
    }
  }
  const marks = Array(m).fill(true);
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (t[i] === e[j]) {
      marks[j] = false;
      i++;
      j++;
    } else if (lcs[i + 1][j] >= lcs[i][j + 1]) i++;
    else j++;
  }
  return marks;
}

function leadingArticle(s: string): string | null {
  const first = normalize(s).split(" ")[0];
  return ARTICLES.includes(first) ? first : null;
}

// Very short words differ by one letter all the time (er/es, du/da, wo/wer),
// so they get no typo allowance; only the umlaut folding applies to them.
function allowedDistance(expected: string): number {
  if (expected.length < 4) return 0;
  return expected.length >= 10 ? 2 : 1;
}

function judge(typed: string, expected: string): Verdict {
  const wrong = (note: string | null): Verdict => ({ outcome: "wrong", expected, note, marks: diffMarks(typed, expected) });
  const marks = diffMarks(typed, expected);

  const article = leadingArticle(expected);
  if (article && leadingArticle(typed) !== article) {
    const named = leadingArticle(typed) ? `“${leadingArticle(typed)}” is wrong: ` : "Don't forget the article: ";
    return wrong(`${named}${expected}`);
  }

  const t = normalize(typed);
  const e = normalize(expected);
  if (t === e) return { outcome: "correct", expected, note: null, marks: marks.map(() => false) };

  const tf = fold(typed);
  const ef = fold(expected);
  if (tf === ef) return { outcome: "near", expected, note: "Mind the umlauts and ß", marks };
  if (tf.length > 0 && distance(tf, ef) <= allowedDistance(ef)) {
    return { outcome: "near", expected, note: "Almost: check the spelling", marks };
  }
  return wrong(null);
}

const RANK: Record<Outcome, number> = { correct: 0, near: 1, wrong: 2 };

/** Check `typed` against `expected` and any other accepted forms; the best result wins. */
export function checkTyped(typed: string, expected: string, accept: string[] = []): Verdict {
  const forms = [expected, ...accept.filter((a) => a !== expected)];
  return bestOf(forms.map((f) => judge(typed, f)));
}

function bestOf(verdicts: Verdict[]): Verdict {
  const best = verdicts.reduce((a, b) => (RANK[b.outcome] < RANK[a.outcome] ? b : a));
  // When nothing matched, show the primary answer rather than a short alternative.
  return best.outcome === "wrong" ? verdicts[0] : best;
}

// --- Grammar practice ------------------------------------------------------------
//
// There the ending IS the answer: "einem" for "einen" or "fahrt" for "fährt" is
// one letter away and completely wrong, so the lenient rules above don't apply.

const spellOut = (s: string) => s.replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss");
const vowels = (s: string) => s.replace(/[^aeiouäöüy]/g, "");
// ein, kein, mein, ihr, ihnen, dieser …: small words that differ only by grammar.
const FUNCTION_WORD = /^(ihnen|(ihr|ihn|m?ein|dein|sein|kein|unser|euer|eur|dies|welch|jed)(e|en|em|er|es)?)$/;

/** A slip that can't be a grammar mistake: one letter off inside a longer word,
 * with the same start, the same vowels and the same ending. */
function isHarmlessTypo(typed: string, expected: string): boolean {
  return (
    expected.length >= 5 &&
    !FUNCTION_WORD.test(expected) &&
    typed[0] === expected[0] &&
    typed.slice(-2) === expected.slice(-2) &&
    vowels(typed) === vowels(expected) &&
    distance(typed, expected) === 1
  );
}

function judgeGrammar(typed: string, expected: string, umlautsCount: boolean): Verdict {
  const marks = diffMarks(typed, expected);
  const verdict = (outcome: Outcome, note: string | null = null): Verdict => ({ outcome, expected, note, marks });
  const t = normalize(typed);
  const e = normalize(expected);
  if (t === e) return { ...verdict("correct"), marks: marks.map(() => false) };

  const tw = t.split(" ");
  const ew = e.split(" ");
  if (tw.length !== ew.length) return verdict("wrong");
  let note = "Almost: check the spelling";
  for (let i = 0; i < ew.length; i++) {
    if (tw[i] === ew[i]) continue;
    if (spellOut(tw[i]) === spellOut(ew[i])) note = "Mind the umlauts and ß";
    else if (fold(tw[i]) === fold(ew[i])) {
      if (umlautsCount) return verdict("wrong", "The umlaut makes the difference here.");
      note = "Mind the umlauts and ß";
    } else if (!isHarmlessTypo(tw[i], ew[i])) return verdict("wrong");
  }
  return verdict("near", note);
}

/** Check a grammar exercise. `umlautsCount`: a missing umlaut is wrong (gaps and
 * corrections, where it is often the point), not just a spelling slip.
 * `mistake`: the wrong sentence to correct, which must not pass unchanged. */
export function checkGrammar(typed: string, expected: string, accept: string[] = [], opts: { umlautsCount?: boolean; mistake?: string } = {}): Verdict {
  if (opts.mistake && normalize(typed) === normalize(opts.mistake)) {
    return { outcome: "wrong", expected, note: "That is still the sentence with the mistake.", marks: diffMarks(typed, expected) };
  }
  return bestOf([expected, ...accept].map((f) => judgeGrammar(typed, f, opts.umlautsCount ?? false)));
}

/** For tapped sentence tiles: the order must be right; punctuation and case are not judged. */
export function checkSentence(tiles: string[], expected: string, accept: string[] = []): Verdict {
  const built = normalize(tiles.join(" "));
  const outcome: Outcome = [expected, ...accept].some((f) => normalize(f) === built) ? "correct" : "wrong";
  return { outcome, expected, note: null, marks: expected.split("").map(() => false) };
}
