import { expect, test } from "vitest";
import { bestVoice, deviceRate, NORMAL, pickVoices, setSpeed, SLOW, SPEED_DEFAULT } from "./speech";

const v = (name: string, lang = "de-DE") => ({ name, lang });
const names = (voices: { name: string; lang: string }[]) => pickVoices(voices, ["female", "male"]).map((x) => x?.name);

test("prefers the natural voice of each gender", () => {
  expect(names([v("Eddy (German (Germany))"), v("Daniel", "en-GB"), v("Markus"), v("Anna")])).toEqual(["Anna", "Markus"]);
});

test("iPhone default set: Anna plus a second, different voice", () => {
  expect(names([v("Anna"), v("Eddy (German (Germany))"), v("Flo (German (Germany))"), v("Reed (German (Germany))")])).toEqual(["Anna", "Reed (German (Germany))"]);
});

test("unknown names still give two different voices", () => {
  expect(names([v("Voice 1"), v("Voice 2")])).toEqual(["Voice 1", "Voice 2"]);
});

test("one German voice plays both, none gives undefined", () => {
  expect(names([v("Anna")])).toEqual(["Anna", "Anna"]);
  expect(names([v("Daniel", "en-GB")])).toEqual([undefined, undefined]);
});

test("bestVoice prefers a premium or enhanced German voice, then the known natural names", () => {
  const voices = [
    { name: "Eddy (German (Germany))", lang: "de-DE", voiceURI: "com.apple.eloquence.de-DE.Eddy" },
    { name: "Anna", lang: "de-DE", voiceURI: "com.apple.voice.compact.de-DE.Anna" },
    { name: "Helena", lang: "de-DE", voiceURI: "com.apple.voice.enhanced.de-DE.Helena" },
    { name: "Samantha", lang: "en-US", voiceURI: "com.apple.voice.premium.en-US.Samantha" },
  ];
  expect(bestVoice(voices)?.name).toBe("Helena");
  expect(bestVoice(voices.filter((x) => x.name !== "Helena"))?.name).toBe("Anna");
  expect(bestVoice([{ name: "Daniel", lang: "en-GB" }])).toBeUndefined();
});

test("the saved speed scales both speeds and stays in range", () => {
  // Tests run in Node: a minimal localStorage is enough here.
  const store = new Map<string, string>();
  globalThis.localStorage = { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v) } as unknown as Storage;
  expect(deviceRate(NORMAL)).toBe(SPEED_DEFAULT);
  setSpeed(5);
  expect(deviceRate(NORMAL)).toBe(1.1);
  setSpeed(0.7);
  expect(deviceRate(SLOW)).toBeCloseTo(0.5, 2);
});
