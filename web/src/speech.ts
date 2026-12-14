// Listening and speaking practice with the browser's built-in speech APIs.
// Free and on-device where the OS supports it; no audio leaves the browser
// except through the OS's own recognizer.

const LANG = "de-DE";

export function speak(text: string) {
  if (!("speechSynthesis" in window)) return;
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = LANG;
  u.rate = 0.9;
  const voice = speechSynthesis.getVoices().find((v) => v.lang.startsWith("de"));
  if (voice) u.voice = voice;
  speechSynthesis.speak(u);
}

export const canSpeak = "speechSynthesis" in window;

type Recognition = {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: (e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
  onerror: (e: { error: string }) => void;
  onend: () => void;
  start: () => void;
};

const RecognitionCtor: (new () => Recognition) | undefined =
  (window as unknown as Record<string, new () => Recognition>).SpeechRecognition ??
  (window as unknown as Record<string, new () => Recognition>).webkitSpeechRecognition;

export const canListen = RecognitionCtor !== undefined;

/** Record one German utterance and return what was heard (best guess first). */
export function listen(): Promise<string[]> {
  return new Promise((resolve, reject) => {
    if (!RecognitionCtor) return reject(new Error("Speech recognition isn't available here."));
    const rec = new RecognitionCtor();
    rec.lang = LANG;
    rec.interimResults = false;
    rec.maxAlternatives = 3;
    let heard: string[] = [];
    rec.onresult = (e) => {
      heard = Array.from(e.results[0], (alt) => alt.transcript);
    };
    rec.onerror = (e) => reject(new Error(`Speech recognition failed: ${e.error}`));
    rec.onend = () => resolve(heard);
    rec.start();
  });
}

const normalize = (s: string) =>
  s
    .toLowerCase()
    .replace(/[.,!?;:"„“”'()]/g, " ")
    .replace(/\s+/g, " ")
    .trim();

/** True if any recognised alternative says the expected German. For a word
 * card the expected text is "der Vater, die Väter"; only the singular is spoken. */
export function matches(heard: string[], expected: string, kind: "word" | "mistake"): boolean {
  const target = normalize(kind === "word" ? expected.split(",")[0] : expected);
  return heard.some((h) => normalize(h) === target);
}
