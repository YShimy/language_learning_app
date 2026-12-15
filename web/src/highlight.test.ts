import { describe, expect, it } from "vitest";
import { splitHighlight } from "./highlight";

describe("splitHighlight", () => {
  it("splits around the first match", () => {
    expect(splitHighlight("Ich sehe den Mann.", "den")).toEqual(["Ich sehe ", "den", " Mann."]);
  });
  it("returns the whole text when nothing matches or no highlight", () => {
    expect(splitHighlight("Ich sehe.", "den")).toEqual(["Ich sehe.", "", ""]);
    expect(splitHighlight("Ich sehe.", null)).toEqual(["Ich sehe.", "", ""]);
  });
});
