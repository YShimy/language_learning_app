// German flashcards: one word of your own vocabulary, its article as a coloured tab (der blue,
// die rose, das green, the app's colours), its meaning and an example sentence. Next goes on.
// Cards come from the app's open /widget/cards endpoint, due and shakiest words first.
const API = "https://deutsch-api-gcpv.onrender.com/widget/cards";

// from parts.js, as it is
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
const out = (margin, button) => VStack({ margin }, button), LOW = { horizontal: -4, bottom: -4 };
// The article colours carry the data, so the card itself stays a calm blue-grey.
const ARTICLE = { der: P("#1F4FA8", "#7FB2FF"), die: P("#B0225E", "#FF8FC4"), das: P("#0B6E55", "#5DF0C4") };
const OTHER = P("#5A6272", "#AEB6C4");
const KIND = { verb: "verb", num: "number", pron: "pronoun", adv: "adverb", adj: "adjective", phrase: "phrase", prep: "preposition", conj: "conjunction" };
const { t, second, main, quiet, box, root, ground } = system({
  ground: P("#F5F7FB", "#14171D"), well: P("#E6EAF2", "#20242C"), ink: P("#141821", "#EEF1F6"),
  gray: P("#141821B3", "#EEF1F6B3"), muted: P("#1418219E", "#EEF1F68C"), accent: ARTICLE.der,
});

const str = v => (typeof v === "string" ? v.trim() : "");
// Every field as a plain string, so a missing one shows nothing.
const card = raw => {
  const article = ARTICLE[raw?.article] ? raw.article : "";
  return { article, lemma: str(raw?.lemma), plural: str(raw?.plural), kind: KIND[raw?.pos] ?? "word",
    meaning: str(raw?.translation), example: str(raw?.example), exampleEn: str(raw?.example_translation) };
};
const cardsOf = s => (Array.isArray(s.cards) ? s.cards : []);
const at = (s, back = 0) => { const list = cardsOf(s), n = list.length; return n ? card(list[(((s.skip - back) % n) + n) % n]) : null; };
const german = c => (c.article ? c.article + " " : "") + c.lemma;
const colorOf = c => ARTICLE[c.article] ?? OTHER;
const plural = c => (c.plural ? "Plural: die " + c.plural : c.article ? "No plural" : "");

const SHORT = { number: "num.", pronoun: "pron.", adverb: "adv.", adjective: "adj.", preposition: "prep.", conjunction: "conj." };
const tab = (c, font) => t(c.article || (font > 13 ? c.kind : SHORT[c.kind] ?? c.kind), font, "bold", { color: ground, background: colorOf(c), cornerRadius: 8, padding: { horizontal: 8 }, height: font > 13 ? 28 : 22, fixedSize: true });
const word = (c, font, o = {}) => t(c.lemma, font, "bold", { color: c.article ? colorOf(c) : "primary", accentable: true, minScale: 0.6, ...LEFT, ...o });

widget = {
  layout: 2,
  initialState: { cards: [], skip: 0 },
  refreshMinutes: 180,
  async load(ctx) {
    const r = await fetch(API);
    if (!r.ok) throw new Error("HTTP " + r.status + " for widget cards: " + (await r.text()).slice(0, 200));
    const data = await r.json();
    if (!Array.isArray(data?.cards)) throw new Error("No cards in the reply");
    // "null" (zero) is skipped: the widget's checker reads that word as a missing value.
    ctx.state.cards = data.cards.filter(c => str(c?.lemma) && str(c?.translation) && str(c?.lemma).toLowerCase() !== "null").slice(0, 30);
    ctx.state.skip = 0;
  },
  actions: {
    next(ctx) { const n = cardsOf(ctx.state).length; if (n) ctx.state.skip = (ctx.state.skip + 1) % n; },
    async reload(ctx) { await widget.load(ctx); },
  },
  leftOut: { small: ["reload"], medium: ["reload"], large: ["reload"], extraLarge: ["reload"] },
  render(ctx) {
    const s = ctx.state, f = ctx.family, c = at(s), n = cardsOf(s).length;
    const col = { ...root, align: "leading", spacing: 0 };
    if (!c) return VStack(col,
      Icon("cards", { font: 28, style: "duotone", color: "primary", fill: ARTICLE.der, label: "Flashcards" }),
      t("German words", 15, "semibold", { padding: { top: 8 } }),
      second("No cards yet", 13),
      Spacer({ minLength: 8 }),
      out(LOW, quiet("Load", "reload", {}, { icon: "arrow-clockwise", ...WIDE })));

    const example = (font, lines, o = {}) => t(c.example || german(c), font, "regular", { lineLimit: lines, ...LEFT, ...o });

    if (f === "small") return VStack(col,
      HStack({ spacing: 6, height: 22 }, tab(c, 13), word(c, 15)),
      example(15, 3, { padding: { top: 2 } }),
      Spacer({ minLength: 8 }),
      out(LOW, quiet("Next word", "next", {}, WIDE)));

    if (f === "medium") return ZStack({ ...root, align: "topTrailing" },
      VStack({ align: "leading", spacing: 0, ...FULL },
        HStack({ spacing: 8, height: 34, padding: { trailing: 96 } }, tab(c, 15), word(c, 28)),
        second(c.meaning, 15, { minScale: 0.7, ...LEFT, padding: { top: 4 } }),
        Spacer({ minLength: 8 }),
        box({ spacing: 6, height: 64, ...LEFT, padding: { horizontal: 16 }, margin: { horizontal: -4, bottom: -4 } }, example(15, 2))),
      out({ top: -4, trailing: -4 }, quiet("Next", "next", {}, { icon: "arrow-right" })));

    // large and extraLarge: the whole card; extraLarge adds the cards just seen.
    const xl = f === "extraLarge";
    // extraLarge: where this card stands in today's deck, 1 dot a card.
    const deck = xl ? [Spacer({ minLength: 16, maxHeight: 16 }), t("This deck", 17, "semibold"),
      Dots({ data: cardsOf(s).map((_, k) => (k < s.skip ? 1 : k === s.skip ? 0.5 : 0)), columns: 10, gap: 0.3, color: ARTICLE.der, today: s.skip, label: s.skip + " of " + n + " cards seen", height: 96, maxWidth: "infinity", padding: { top: 12 } }),
      second(s.skip + " of " + n + " cards seen", 13, { padding: { top: 8 } })] : [];
    return VStack(col,
      HStack({ spacing: 12, height: 28 }, tab(c, 15), second("Card " + (s.skip + 1) + " of " + n, 15, { monospacedDigit: true })),
      word(c, 34, { padding: { top: 12 } }),
      second(plural(c), 15, { height: 20, padding: { top: 2 } }),
      t(c.meaning, 17, "semibold", { lineLimit: 2, ...LEFT, padding: { top: 8 } }),
      Spacer({ minLength: 12, maxHeight: 12 }),
      box({ spacing: 8, height: xl ? 120 : 112, ...LEFT, padding: { horizontal: 16 }, margin: { horizontal: -4 } },
        example(15, 2, { weight: "semibold" }), second(c.exampleEn || c.meaning, 15, { lineLimit: 2, ...LEFT })),
      ...deck,
      Spacer({ minLength: 12 }),
      out(LOW, main("Next word", "next", {}, { icon: "arrow-right", ...WIDE })));
  },
  lockScreen: {
    circular: ctx => { const c = at(ctx.state); return VStack({ spacing: 0 }, Text(c ? c.article || c.kind : "Wort", { font: 13, color: "secondary", lineLimit: 1, minScale: 0.6 }), Text(c ? c.lemma : "–", { font: 15, weight: "semibold", lineLimit: 1, minScale: 0.5 })); },
    rectangular: ctx => { const c = at(ctx.state); return VStack({ align: "leading", spacing: 0, maxWidth: "infinity", frameAlign: "leading" },
      Text(c ? german(c) : "German words", { font: 15, weight: "semibold", lineLimit: 1, minScale: 0.6 }),
      Text(c ? c.meaning : "Cards load in the widget", { font: 15, color: "secondary", lineLimit: 2 })); },
    inline: ctx => { const c = at(ctx.state); return Text(c ? german(c) + " · " + c.meaning : "German words", { lineLimit: 1 }); },
  },
};
