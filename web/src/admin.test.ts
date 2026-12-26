import { describe, expect, it } from "vitest";
import { lastSeen } from "./admin";

describe("lastSeen", () => {
  const now = new Date(2026, 11, 26, 0, 30); // just after midnight
  const at = (...a: [number, number, number, number]) => new Date(...a).toISOString();
  it("counts calendar days, not 24-hour blocks", () => {
    expect(lastSeen(at(2026, 11, 26, 0), now)).toBe("here today");
    expect(lastSeen(at(2026, 11, 25, 23), now)).toBe("here yesterday");
    expect(lastSeen(at(2026, 11, 20, 12), now)).toBe("here 6 days ago");
    expect(lastSeen(null, now)).toBe("never here");
  });
});
