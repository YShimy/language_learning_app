import { describe, expect, it } from "vitest";
import type { UnitSummary } from "./api";
import { groupCourse } from "./group";

const l = (position: number, level: string | null, unit_title: string | null) =>
  ({ position, level, unit_title, title: `L${position}` }) as UnitSummary;

describe("groupCourse", () => {
  it("groups by level then unit, in order", () => {
    const g = groupCourse([l(1, "PRE-A1", "U1"), l(2, "PRE-A1", "U1"), l(10, "A1.1", "U2"), l(24, "A1.2", "U3"), l(35, "A1.2", "U4")]);
    expect(g.map((x) => x.level)).toEqual(["PRE-A1", "A1.1", "A1.2"]);
    expect(g[2].units.map((u) => [u.title, u.lessons.map((x) => x.position)])).toEqual([["U3", [24]], ["U4", [35]]]);
  });
  it("puts lessons outside the plan under Extra", () => {
    expect(groupCourse([l(90, null, null)])[0].level).toBe("Extra");
  });
});
