import { expect, test } from "vitest";
import { pickVoices } from "./speech";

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
