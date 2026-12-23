import { expect, test } from "vitest";
import type { MissionSummary } from "./api";
import { suggestedMission } from "./talk";

const m = (lesson: number, over: Partial<MissionSummary> = {}): MissionSummary => ({
  slug: `m${lesson}`, lesson, title: "", unlocked: true, times_done: 0, goals_reached: null, goals_total: 3, ...over,
});

test("suggests the latest open mission that was never done", () => {
  expect(suggestedMission([m(1), m(2), m(3, { times_done: 1 }), m(4, { unlocked: false })])?.lesson).toBe(2);
  expect(suggestedMission([m(1, { times_done: 2 })])).toBeUndefined();
});
