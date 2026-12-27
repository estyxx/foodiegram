// @ts-check
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  formatKcal,
  mealGroups,
  portionLabel,
  targetLine,
  targetShare,
} from "../js/lib/calories.js";

/**
 * @param {string} meal
 * @param {number} kcal
 * @param {boolean} [is_estimate]
 */
function food(meal, kcal, is_estimate = true) {
  return { id: 1, meal, name: "x", portions: 1, kcal, is_estimate, recipe_code: null };
}

/**
 * @param {number} total
 * @param {number | null} target
 */
function day(total, target) {
  return {
    day: "2026-12-27",
    total_kcal: total,
    target_kcal: target,
    left_kcal: target === null ? null : target - total,
    entries: [],
  };
}

test("estimates are marked, exact numbers are not", () => {
  assert.equal(formatKcal(1240, true), "≈ 1,240");
  assert.equal(formatKcal(90), "90");
});

test("the target line says what is left, what is over, or that there is none", () => {
  assert.equal(targetLine(day(1240, 1800)), "560 left of 1,800");
  assert.equal(targetLine(day(2000, 1800)), "200 over your target of 1,800");
  assert.match(targetLine(day(1240, null)), /No daily target/);
});

test("the bar stops at full", () => {
  assert.equal(targetShare(day(900, 1800)), 0.5);
  assert.equal(targetShare(day(4000, 1800)), 1);
  assert.equal(targetShare(day(900, null)), 0);
});

test("meals come in the order of the day, empty ones left out", () => {
  const groups = mealGroups([food("snack", 80), food("breakfast", 300, false), food("snack", 20)]);
  assert.deepEqual(
    groups.map(({ title, kcal, isEstimate }) => [title, kcal, isEstimate]),
    [
      ["Breakfast", 300, false],
      ["Snacks", 100, true],
    ],
  );
});

test("portions are worded only when not exactly one", () => {
  assert.equal(portionLabel(1), "");
  assert.equal(portionLabel(0.5), "½ portion");
  assert.equal(portionLabel(1.5), "1½ portions");
});
