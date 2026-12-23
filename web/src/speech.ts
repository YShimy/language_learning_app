// Read German aloud with the browser's built-in speech synthesis. Free and
// on-device. (Speech recognition was removed: it is unreliable on iPhone.)

const LANG = "de-DE";

type Gender = "female" | "male";
type VoiceLike = { name: string; lang: string };

// Web Speech doesn't say whether a voice is male or female, so known German
// voices are listed by name, the most natural first. The last few of each list
// are Apple's robotic ones: still better than one voice playing both people.
const KNOWN: Record<Gender, string[]> = {
  female: ["Anna", "Petra", "Helena", "Katja", "Amala", "Hedda", "Google Deutsch", "Sandy", "Shelley", "Flo"],
  male: ["Markus", "Martin", "Viktor", "Yannick", "Conrad", "Killian", "Stefan", "Reed", "Eddy", "Rocko"],
};

/** A German voice for each speaker. They are different voices if the device has two. */
export function pickVoices<V extends VoiceLike>(voices: readonly V[], genders: readonly Gender[]): (V | undefined)[] {
  const german = voices.filter((v) => v.lang.toLowerCase().startsWith("de"));
  const used = new Set<V>();
  const named = genders.map((g) => {
    const found = KNOWN[g].map((n) => german.find((v) => !used.has(v) && new RegExp(`\\b${n}\\b`).test(v.name))).find((v) => v);
    if (found) used.add(found);
    return found;
  });
  return named.map((v) => {
    if (v) return v;
    const other = german.find((o) => !used.has(o)) ?? german[0];
    if (other) used.add(other);
    return other;
  });
}

function utterance(text: string, rate: number, voice?: SpeechSynthesisVoice) {
  const u = new SpeechSynthesisUtterance(text);
  u.lang = LANG;
  u.rate = rate;
  if (voice) u.voice = voice;
  return u;
}

export function speak(text: string, rate = 0.9) {
  if (!canSpeak) return;
  speechSynthesis.cancel();
  speechSynthesis.speak(utterance(text, rate, speechSynthesis.getVoices().find((v) => v.lang.startsWith("de"))));
}

export function stopSpeaking() {
  if (canSpeak) speechSynthesis.cancel();
}

export type Line = { speaker: number; de: string };

/** Play a conversation line by line. Returns a function that stops it (onDone is then not called). */
export function speakLines(lines: readonly Line[], genders: readonly Gender[], rate: number, onLine: (i: number) => void, onDone: () => void): () => void {
  const voices = pickVoices(speechSynthesis.getVoices(), genders);
  const shared = voices.length > 1 && voices[0] === voices[1];
  let stopped = false;
  let watchdog: ReturnType<typeof setTimeout> | undefined;
  const play = (i: number) => {
    if (stopped) return;
    if (i === lines.length) {
      stopped = true;
      return onDone();
    }
    onLine(i);
    const { speaker, de } = lines[i];
    const u = utterance(de, rate, voices[speaker]);
    // With a single German voice, pitch is what tells the two people apart.
    if (shared) u.pitch = genders[speaker] === "male" ? 0.7 : 1.2;
    let ended = false;
    const next = () => {
      if (ended) return;
      ended = true;
      clearTimeout(watchdog);
      if (!stopped) setTimeout(() => play(i + 1), 250);
    };
    u.onend = next;
    u.onerror = next;
    // Some browsers now and then never report the end of a line; don't hang on it.
    watchdog = setTimeout(next, (4000 + de.length * 150) / rate);
    speechSynthesis.speak(u);
  };
  speechSynthesis.cancel();
  play(0);
  return () => {
    stopped = true;
    clearTimeout(watchdog);
    speechSynthesis.cancel();
  };
}

export const canSpeak = typeof window !== "undefined" && "speechSynthesis" in window;
// Browsers load the voice list on first request; ask early so it's there when needed.
if (canSpeak) speechSynthesis.getVoices();
