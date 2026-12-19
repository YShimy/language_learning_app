// Vocab flashcards: one word of your own vocabulary with its article (in its colour) and an
// example sentence. Flip shows the English; Next goes to the next card. Cards come from the
// app's open /widget/cards endpoint: due and shakiest words first.
const API = "https://deutsch-api-gcpv.onrender.com/widget/cards";

const FULL = { maxWidth: "infinity", maxHeight: "infinity" };
const system = ({ ground = { light: "#FFFFFF", dark: "#1F1F1F" }, well = { light: "#F4F4F4", dark: "#2C2C2C" }, ink = { light: "#1A1A1A", dark: "#EFEFEF" }, gray = { light: "#1A1A1AB3", dark: "#EFEFEFB3" }, accent = ink, muted = { light: "#1A1A1A9E", dark: "#EFEFEF8C" } } = {}) => {
  const t = (s, font, weight, o = {}) => Text(String(s), { font, weight, color: ink, lineLimit: 1, ...o }), pill = (label, color, { icon, font = 15, ...o }) => HStack({ spacing: 6, clip: "capsule", ...o }, icon ? Icon(icon, { font: 17, weight: "semibold", color }) : null, t(label, font, "semibold", { color, padding: { trailing: icon ? 4 : 0 } }));
  return { ground, well, ink, gray, accent, muted, t, second: (s, font = 15, o = {}) => t(s, font, "regular", { color: gray, ...o }),
    main: (label, action, args, o = {}) => Button({ action, args }, pill(label, ground, { height: 40, padding: { horizontal: 16 }, background: ink, ...o })),
    quiet: (label, action, args, o = {}) => Button({ action, args }, pill(label, ink, { height: 32, padding: { horizontal: 12 }, border: { color: { color: ink, opacity: 0.2 }, width: 1 }, ...o })),
    round: (icon, label, action, args, o = {}) => Button({ action, args }, Icon(icon, { label, font: 17, color: gray, width: 32, height: 32, ...o })),
    tile: (name, o = {}) => Icon(name, { font: 20, color: accent, width: 36, height: 36, background: well, cornerRadius: 12, ...o }),
    hero: (label, value, font = 34, o = {}) => VStack({ align: "leading", spacing: 2 }, t(label, 15, "regular", { color: gray }), t(value, font, "bold", { contentTransition: "numericText", accentable: true, ...o })),
    pair: (title, line, font = 15, o = {}) => VStack({ align: "leading", spacing: font > 13 ? 6 : 4, maxWidth: "infinity", frameAlign: "leading" }, t(title, font, "semibold", o), line ? t(line, font, "regular", { color: gray, ...o }) : null),
    chip: (value, font = 15, o = {}) => t(value, font, "bold", { color: ground, background: accent, cornerRadius: 10, height: 36, padding: { horizontal: 8 }, ...o }),
    box: (o, ...kids) => VStack({ align: "leading", spacing: 6, padding: 12, background: well, cornerRadius: 16, ...o }, kids),
    root: { containerBackground: { linear: [ground, ground] }, tint: accent, color: ink, lineGap: 3, padding: 4, ...FULL } }; };

const P = (light, dark) => ({ light, dark }), LEFT = { maxWidth: "infinity", frameAlign: "leading" }, WIDE = { maxWidth: "infinity" };
// The same article colours as the app: der blue, die rose, das green.
const ARTICLE = { der: P("#1F4FA8", "#7FB2FF"), die: P("#B0225E", "#FF8FC4"), das: P("#0B6E55", "#5DF0C4") };
const INK = P("#141821", "#EEF1F6");
const { t, second, main, quiet, round, box, root, ground, muted } = system({
  ground: P("#F5F7FB", "#14171D"), well: P("#E6EAF2", "#20242C"), ink: INK, gray: P("#141821B3", "#EEF1F6B3"),
  muted: P("#1418219E", "#EEF1F68C"), accent: ARTICLE.der,
});

const OTHER = P("#5A6272", "#AEB6C4");
const KIND = { verb: "verb", num: "number", pron: "pronoun", adv: "adverb", adj: "adjective", phrase: "phrase", prep: "prep.", conj: "conj." };
const str = v => (v == null ? "" : String(v));
// The card as plain strings, so a missing field shows nothing rather than "null".
const cardAt = (s, k = 0) => {
  const c = s.cards.length ? s.cards[(s.i + k) % s.cards.length] : null;
  if (!c) return null;
  const article = ARTICLE[c.article] ? c.article : "";
  return { article, lemma: str(c.lemma) || "–", plural: str(c.plural), pos: str(c.pos), translation: str(c.translation) || "–", example: str(c.example), example_translation: str(c.example_translation) };
};
const colorOf = c => ARTICLE[c?.article] ?? OTHER;
const german = c => (c.article ? c.article + " " : "") + c.lemma;
const plural = c => (c.plural ? "Plural: die " + c.plural : c.article ? "No plural" : "");

// The tab names the article in its colour, or the kind of word for a verb, number and so on.
const tabText = c => c?.article || KIND[c?.pos] || "word";
const tab = (c, font = 15) => t(tabText(c), font, "bold", { color: ground, background: colorOf(c), cornerRadius: 8, padding: { horizontal: 8 }, height: font > 13 ? 28 : 22 });
const word = (c, font, o = {}) => t(c.lemma, font, "bold", { color: c.article ? colorOf(c) : INK, accentable: true, minScale: 0.6, ...LEFT, ...o });
const flipButton = (s, o = {}) => quiet(s.flipped ? "Hide" : "Flip", "flip", {}, { icon: s.flipped ? "eye-slash" : "eye", ...o });

const empty = ctx => VStack({ ...root, align: "leading", spacing: 4 },
  Icon("book-open", { font: 28, style: "duotone", color: INK, fill: ARTICLE.der, label: "Vocabulary" }),
  t("German words", 15, "semibold"),
  second(ctx.loadError ? "Word list not reached" : "Loading your words", 13),
  Spacer({ minLength: 0 }),
  quiet("Reload", "reload", undefined, { icon: "arrow-clockwise", ...WIDE }));

widget = {
  layout: 2,
  initialState: { cards: [], i: 0, flipped: false },
  refreshMinutes: 180,
  async load(ctx) {
    const r = await fetch(API);
    if (!r.ok) throw new Error("HTTP " + r.status + " for widget cards: " + (await r.text()).slice(0, 200));
    const data = await r.json();
    if (!Array.isArray(data?.cards)) throw new Error("No cards in the reply");
    ctx.state.cards = data.cards.filter(c => c && c.lemma && c.translation).slice(0, 30);
    ctx.state.i = ctx.state.cards.length ? ctx.state.i % ctx.state.cards.length : 0;
    ctx.state.flipped = false;
  },
  actions: {
    flip(ctx) { ctx.state.flipped = !ctx.state.flipped; },
    next(ctx) { if (ctx.state.cards.length) ctx.state.i = (ctx.state.i + 1) % ctx.state.cards.length; ctx.state.flipped = false; },
    async reload(ctx) { await widget.load(ctx); },
  },
  render(ctx) {
    const s = ctx.state, f = ctx.family, c = cardAt(s);
    if (!c) return empty(ctx);
    const meaning = (font, o = {}) => t(c.translation, font, "semibold", { lineLimit: 2, ...LEFT, ...o });
    const example = (font, lines, o = {}) => t(c.example || german(c), font, "regular", { lineLimit: lines, ...LEFT, ...o });
    const exampleEn = (font, lines, o = {}) => second(c.example_translation || c.translation, font, { lineLimit: lines, ...LEFT, ...o });
    const count = "Card " + (s.i + 1) + " of " + s.cards.length;

    if (f === "small") return VStack({ ...root, align: "leading", spacing: 0 },
      HStack({ spacing: 6, height: 24 }, tab(c, 13), word(c, 17)),
      ZStack({ align: "topLeading", height: 58, ...LEFT, padding: { top: 6 } },
        example(15, 3, { hidden: s.flipped }), meaning(15, { lineLimit: 3, hidden: !s.flipped })),
      Spacer({ minLength: 8 }),
      HStack({ spacing: 8 }, flipButton(s, { ...WIDE }), round("arrow-right", "Next card", "next", {}, { frameAlign: "trailing" })));

    if (f === "medium") return HStack({ ...root, align: "top", spacing: 12 },
      VStack({ align: "leading", spacing: 0, ...FULL },
        HStack({ spacing: 8, height: 34 }, tab(c), word(c, 28)),
        ZStack({ align: "topLeading", height: 24, ...LEFT, padding: { top: 4 } },
          second(plural(c), 15, { hidden: s.flipped }), meaning(15, { lineLimit: 1, minScale: 0.7, hidden: !s.flipped })),
        Spacer({ minLength: 4 }),
        ZStack({ align: "topLeading", height: 44, ...LEFT },
          example(15, 2, { hidden: s.flipped }), exampleEn(15, 2, { hidden: !s.flipped }))),
      VStack({ align: "trailing", spacing: 8, width: 88, maxHeight: "infinity" },
        second(String(s.i + 1) + " of " + s.cards.length, 13, { monospacedDigit: true, height: 20 }),
        Spacer({ minLength: 0 }),
        flipButton(s, { ...WIDE }),
        quiet("Next", "next", {}, { icon: "arrow-right", ...WIDE })));

    // large, extraLarge and the iPad's wide size share the card; the larger ones add what comes next.
    const cardBlock = (height) => VStack({ align: "leading", spacing: 0, ...LEFT },
      second("German · " + count, 15),
      HStack({ spacing: 10, padding: { top: 12 }, height: 52 }, tab(c, 17), word(c, 34)),
      second(plural(c), 15, { padding: { top: 4 }, height: 22 }),
      ZStack({ align: "leading", height: 32, ...LEFT, padding: { top: 8 } },
        meaning(17, { lineLimit: 1, minScale: 0.7, hidden: !s.flipped }), t("Meaning hidden", 15, "regular", { color: muted, hidden: s.flipped })),
      Spacer({ minLength: 12, maxHeight: 12 }),
      box({ spacing: 8, height, ...LEFT, padding: { horizontal: 16, vertical: 12 } },
        example(17, 3, { weight: "semibold" }),
        exampleEn(15, 2, { hidden: !s.flipped })));
    const controls = HStack({ spacing: 8 }, flipButton(s, { height: 40, width: 100 }), main("Next card", "next", {}, { icon: "arrow-right", ...WIDE }));
    const upNext = n => List({ id: "next", spacing: 0 },
      Header({ height: 32 }, t("Up next", 17, "semibold", { minScale: 0.8, ...LEFT })),
      Array.from({ length: Math.min(n, s.cards.length - 1) }, (_, k) => cardAt(s, k + 1)).map(o =>
        HStack({ spacing: 10, height: 40, ...LEFT },
          t(o.article, 15, "bold", { color: colorOf(o), width: 34, frameAlign: "leading" }),
          t(o.lemma, 15, "semibold", { ...LEFT }),
          second(o.translation, 15, { maxWidth: 130, frameAlign: "trailing", textAlign: "trailing" }))));
    const deck = () => VStack({ align: "leading", spacing: 8, ...LEFT },
      t("This deck", 17, "semibold"),
      Dots({ data: s.cards.map((_, k) => (k < s.i ? 1 : 0)), columns: 15, gap: 0.3, color: ARTICLE.der, today: s.i, label: s.i + " of " + s.cards.length + " cards seen", height: 36, maxWidth: "infinity" }),
      second(s.i + " of " + s.cards.length + " cards seen", 13, { color: muted }));

    if (f === "extraWide") return HStack({ ...root, align: "top", spacing: 32 },
      VStack({ align: "leading", spacing: 0, ...FULL }, cardBlock(118), Spacer({ minLength: 12 }), controls),
      VStack({ align: "leading", spacing: 16, ...FULL }, upNext(5), deck()));
    if (f === "extraLarge") return VStack({ ...root, align: "leading", spacing: 0 },
      cardBlock(118), Spacer({ minLength: 16, maxHeight: 16 }), controls, Spacer({ minLength: 16, maxHeight: 16 }), upNext(4));
    return VStack({ ...root, align: "leading", spacing: 0 }, cardBlock(118), Spacer({ minLength: 12 }), controls);
  },
  extraWide: ctx => widget.render(ctx),
  lockScreen: {
    circular: ctx => { const c = cardAt(ctx.state); return VStack({ spacing: 0 }, Text(c?.article ?? "Wort", { font: 13, color: "secondary", lineLimit: 1 }), Text(c ? c.lemma : "–", { font: 15, weight: "semibold", lineLimit: 1, minScale: 0.6 })); },
    rectangular: ctx => { const c = cardAt(ctx.state); return VStack({ align: "leading", spacing: 0, maxWidth: "infinity", frameAlign: "leading" },
      Text(c ? german(c) : "Flashcards", { font: 15, weight: "semibold", lineLimit: 1, minScale: 0.6 }),
      Text(c ? c.translation : "Loading your words", { font: 15, color: "secondary", lineLimit: 2 })); },
    inline: ctx => { const c = cardAt(ctx.state); return Text(c ? german(c) : "Flashcards", { lineLimit: 1 }); },
  },
};
