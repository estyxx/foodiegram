// @ts-check
import assert from "node:assert/strict";
import { test } from "node:test";

import { barParts, dishLine, formatKcal, hasCalories, portionLabel } from "../js/lib/calories.js";

const TODAY = "2026-12-27";

/**
 * @param {{ day?: string, eaten?: number, planned?: number, target?: number | null }} [numbers]
 */
function food({ day = TODAY, eaten = 0, planned = 0, target = null } = {}) {
  return {
    day,
    eaten_kcal: eaten,
    planned_kcal: planned,
    target_kcal: target,
    left_kcal: target === null ? null : target - eaten - planned,
    uncounted_dishes: 0,
    dishes: [],
    extras: [],
  };
}

test("estimates are marked, exact numbers are not", () => {
  assert.equal(formatKcal(1240, true), "≈ 1,240");
  assert.equal(formatKcal(90), "90");
});

test("the bar is eaten, planned, then left, and fills the target", () => {
  assert.deepEqual(barParts(food({ eaten: 900, planned: 450, target: 1800 })), [
    { kind: "eaten", kcal: 900, share: 0.5 },
    { kind: "planned", kcal: 450, share: 0.25 },
    { kind: "left", kcal: 450, share: 0.25 },
  ]);
});

test("past the target the bar is all food, and says by how much", () => {
  assert.deepEqual(barParts(food({ eaten: 1500, planned: 500, target: 1800 })), [
    { kind: "eaten", kcal: 1500, share: 0.75 },
    { kind: "planned", kcal: 500, share: 0.25 },
    { kind: "over", kcal: 200, share: 0 },
  ]);
});

test("a day still ahead shows its plan, not zero eaten", () => {
  assert.deepEqual(
    barParts(food({ planned: 520, target: 1800 })).map((part) => part.kind),
    ["planned", "left"],
  );
});

test("without a target nothing is left or over", () => {
  assert.deepEqual(
    barParts(food({ eaten: 300 })).map((part) => part.kind),
    ["eaten"],
  );
  assert.equal(barParts(food())[0].share, 0);
});

test("an empty day shows only when it is today", () => {
  assert.equal(hasCalories(food(), TODAY), true);
  assert.equal(hasCalories(food({ day: "2026-12-26" }), TODAY), false);
  assert.equal(hasCalories(food({ day: "2026-12-28", planned: 480 }), TODAY), true);
});

test("a dish says it was eaten, or what a portion would add", () => {
  const dish = { meal_id: 1, kcal: 480, is_estimate: true, is_eaten: false };
  assert.equal(dishLine(dish), "≈ 480 kcal a portion");
  assert.equal(dishLine({ ...dish, is_eaten: true }), "✓ Eaten · ≈ 480 kcal");
});

test("portions are worded only when not exactly one", () => {
  assert.equal(portionLabel(1), "");
  assert.equal(portionLabel(0.5), "½ portion");
  assert.equal(portionLabel(1.5), "1½ portions");
});
