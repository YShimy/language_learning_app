// Read German aloud. With the natural voice set up on the server (Google's
// neural voices, cached there: see api/app/tts.py) every Listen button plays
// that; otherwise, or if it fails, the phone's built-in voice reads instead.
// (Speech recognition was removed: it is unreliable on iPhone.)

import { config } from "./api";

const LANG = "de-DE";

// Speeds are relative: callers say NORMAL or SLOW, and the speed chosen in
// Settings scales both. The device voice at rate 1 is a fast, clipped pace for a
// learner, so the default sits a little below it.
export const NORMAL = 1;
export const SLOW = 0.72;
const SPEED_KEY = "deutsch.speechSpeed";
export const SPEED_DEFAULT = 0.85;
export const SPEED_MIN = 0.6;
export const SPEED_MAX = 1.1;

export function savedSpeed(): number {
  const v = Number(localStorage.getItem(SPEED_KEY));
  return v >= SPEED_MIN && v <= SPEED_MAX ? v : SPEED_DEFAULT;
}

export function setSpeed(v: number) {
  localStorage.setItem(SPEED_KEY, String(Math.min(SPEED_MAX, Math.max(SPEED_MIN, v))));
}

/** The rate the device voice gets for a relative speed. */
export const deviceRate = (speed: number) => +(speed * savedSpeed()).toFixed(2);

type Gender = "female" | "male";
type VoiceLike = { name: string; lang: string };

// Web Speech doesn't say whether a voice is male or female, so known German
// voices are listed by name, the most natural first. The last few of each list
// are Apple's robotic ones: still better than one voice playing both people.
const KNOWN: Record<Gender, string[]> = {
  female: ["Anna", "Petra", "Helena", "Katja", "Amala", "Hedda", "Google Deutsch", "Sandy", "Shelley", "Flo"],
  male: ["Markus", "Martin", "Viktor", "Yannick", "Conrad", "Killian", "Stefan", "Reed", "Eddy", "Rocko"],
};

// Apple marks its better voices in the voice URI: "enhanced", "premium".
const quality = (v: { voiceURI?: string; name: string }) => {
  const id = `${v.voiceURI ?? ""} ${v.name}`.toLowerCase();
  return id.includes("premium") ? 2 : id.includes("enhanced") ? 1 : 0;
};

/** The most natural German voice the device offers. */
export function bestVoice<V extends VoiceLike & { voiceURI?: string }>(voices: readonly V[]): V | undefined {
  const german = voices.filter((v) => v.lang.toLowerCase().startsWith("de"));
  const order = [...KNOWN.female, ...KNOWN.male];
  const rank = (v: V) => {
    const i = order.findIndex((n) => new RegExp(`\\b${n}\\b`).test(v.name));
    return quality(v) * 100 - (i === -1 ? order.length : i);
  };
  return [...german].sort((a, b) => rank(b) - rank(a))[0];
}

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

// ---- Natural voice ------------------------------------------------------

let natural: boolean | null = null; // null: not asked yet
let naturalCheck: Promise<boolean> | null = null;

/** Ask the API once whether the natural voice is set up. */
export function naturalVoice(): Promise<boolean> {
  if (natural !== null) return Promise.resolve(natural);
  if (!config.apiKey || typeof fetch === "undefined") return Promise.resolve(false);
  naturalCheck ??= fetch(`${config.apiUrl}/api/tts/status`, { headers: { authorization: `Bearer ${config.apiKey}` } })
    .then((r) => (r.ok ? r.json() : { enabled: false }))
    .then((b: { enabled: boolean }) => (natural = !!b.enabled))
    .catch(() => {
      naturalCheck = null; // offline: ask again next time
      return false;
    });
  return naturalCheck;
}

/** The speaking rate both voices get for a relative speed. */
const rateFor = (speed: number) => Math.min(1.5, Math.max(0.5, +(speed * savedSpeed()).toFixed(2)));

type Clip = { url: string; rateApplied: boolean };
const clips = new Map<string, Promise<Clip>>();

/** Fetch (once per app run) the natural-voice clip of a text. */
function clip(text: string, gender: Gender, rate: number): Promise<Clip> {
  const key = `${gender}|${rate}|${text}`;
  let p = clips.get(key);
  if (!p) {
    p = fetch(`${config.apiUrl}/api/tts`, {
      method: "POST",
      headers: { authorization: `Bearer ${config.apiKey}`, "content-type": "application/json" },
      body: JSON.stringify({ text, gender, rate }),
      signal: AbortSignal.timeout(20000),
    }).then(async (r) => {
      if (!r.ok) throw new Error(`tts ${r.status}`);
      return { url: URL.createObjectURL(await r.blob()), rateApplied: r.headers.get("X-Tts-Rate-Applied") !== "0" };
    });
    p.catch(() => clips.delete(key)); // a failure is not remembered
    clips.set(key, p);
  }
  return p;
}

/** Start fetching clips that will be needed soon (the next listening exercise). */
export function prefetch(texts: readonly string[], speed = NORMAL) {
  void naturalVoice().then((on) => {
    if (on) texts.forEach((t) => clip(t, "female", rateFor(speed)).catch(() => undefined));
  });
}

// iPhone plays sound only from a tap. A clip arrives after a network wait, when
// the tap is over, so the app keeps ONE audio element and "unlocks" it with a
// moment of silence on the first tap; after that it may play at any time.
const player = typeof Audio !== "undefined" ? new Audio() : null;
function silentWav(): string {
  const samples = 800; // 0.1 s at 8 kHz, 8-bit mono
  const b = new DataView(new ArrayBuffer(44 + samples));
  const str = (o: number, t: string) => [...t].forEach((c, i) => b.setUint8(o + i, c.charCodeAt(0)));
  str(0, "RIFF"); b.setUint32(4, 36 + samples, true); str(8, "WAVE"); str(12, "fmt ");
  b.setUint32(16, 16, true); b.setUint16(20, 1, true); b.setUint16(22, 1, true);
  b.setUint32(24, 8000, true); b.setUint32(28, 8000, true); b.setUint16(32, 1, true); b.setUint16(34, 8, true);
  str(36, "data"); b.setUint32(40, samples, true);
  for (let i = 0; i < samples; i++) b.setUint8(44 + i, 128);
  return URL.createObjectURL(new Blob([b], { type: "audio/wav" }));
}
if (player && typeof window !== "undefined") {
  const unlock = () => {
    player.src = silentWav();
    player.play().catch(() => undefined);
  };
  window.addEventListener("pointerdown", unlock, { once: true, capture: true });
  // Let clips play with the ring/silent switch on, like other media.
  const session = (navigator as Navigator & { audioSession?: { type: string } }).audioSession;
  if (session) session.type = "playback";
}

let playing = 0; // bumps on every new speak/stop, so a late clip never plays over a newer one

function playClip(c: Clip, rate: number): Promise<void> {
  if (!player) return Promise.reject(new Error("no audio"));
  player.src = c.url;
  // Voices that ignored the speaking rate are slowed here, keeping their pitch.
  player.playbackRate = c.rateApplied ? 1 : rate;
  (player as HTMLAudioElement & { webkitPreservesPitch?: boolean }).webkitPreservesPitch = true;
  player.preservesPitch = true;
  return new Promise((resolve, reject) => {
    player.onended = () => resolve();
    player.onerror = () => reject(new Error("audio error"));
    player.play().catch(reject);
  });
}

function stopAll() {
  playing++;
  if (player) {
    player.onended = player.onerror = null;
    player.pause();
  }
  if (canSpeak) speechSynthesis.cancel();
}

function speakDevice(text: string, speed: number) {
  if (!canSpeak) return;
  speechSynthesis.speak(utterance(text, deviceRate(speed), bestVoice(speechSynthesis.getVoices())));
}

/** Read one text aloud: the natural voice if it is set up, else the phone's. */
export function speak(text: string, speed = NORMAL) {
  stopAll();
  const run = playing;
  void (async () => {
    if (await naturalVoice()) {
      try {
        const rate = rateFor(speed);
        const c = await clip(text, "female", rate);
        if (run === playing) await playClip(c, rate);
        return;
      } catch {
        if (run !== playing) return;
      }
    }
    if (run === playing) speakDevice(text, speed);
  })();
}

export function stopSpeaking() {
  stopAll();
}

export type Line = { speaker: number; de: string };

/** Play a conversation line by line, each speaker in their own voice. Returns a
 *  function that stops it (onDone is then not called). */
export function speakLines(lines: readonly Line[], genders: readonly Gender[], speed: number, onLine: (i: number) => void, onDone: () => void): () => void {
  stopAll();
  const run = playing;
  let device: (() => void) | null = null;
  void (async () => {
    if (await naturalVoice()) {
      const rate = rateFor(speed);
      // Ask for every line at once; each usually arrives while the one before plays.
      const pending = lines.map((l) => clip(l.de, genders[l.speaker] ?? "female", rate));
      pending.forEach((p) => p.catch(() => undefined));
      try {
        for (let i = 0; i < lines.length; i++) {
          const c = await pending[i];
          if (run !== playing) return;
          onLine(i);
          await playClip(c, rate);
          if (run !== playing) return;
          await new Promise((r) => setTimeout(r, 250));
        }
        if (run === playing) onDone();
        return;
      } catch {
        if (run !== playing) return;
      }
    }
    if (run === playing) device = speakLinesDevice(lines, genders, speed, onLine, onDone);
  })();
  return () => {
    device?.();
    stopAll();
  };
}

function speakLinesDevice(lines: readonly Line[], genders: readonly Gender[], speed: number, onLine: (i: number) => void, onDone: () => void): () => void {
  if (!canSpeak) {
    onDone();
    return () => undefined;
  }
  const rate = deviceRate(speed);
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
