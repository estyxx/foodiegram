// @ts-check

import { formatPortion } from "./format.js";

/** @typedef {import("../api/client.js").FoodDay} FoodDay */
/** @typedef {import("../api/client.js").DishCalories} DishCalories */

const NUMBER = new Intl.NumberFormat("en-GB");

/**
 * "1,240"; an estimate is marked "≈ 1,240".
 * @param {number} kcal
 * @param {boolean} [isEstimate]
 * @returns {string}
 */
export function formatKcal(kcal, isEstimate = false) {
  return `${isEstimate ? "≈ " : ""}${NUMBER.format(kcal)}`;
}

/**
 * Whether a day has anything to say. An empty past day is unknown, not zero,
 * and an empty future day has nothing in it yet; today always counts.
 * @param {FoodDay} food
 * @param {string} today ISO date
 * @returns {boolean}
 */
export function hasCalories(food, today) {
  return (
    food.day === today ||
    food.eaten_kcal > 0 ||
    food.planned_kcal > 0 ||
    food.extras.length > 0
  );
}

/**
 * One stretch of the day's bar, and the number that explains it.
 * @typedef {object} BarPart
 * @property {"eaten" | "planned" | "left" | "over"} kind
 * @property {number} kcal
 * @property {number} share Its width in the bar, 0 to 1; over has none.
 */

/**
 * The day as one bar: eaten, then still planned, then left. The bar is as long
 * as the target, or as the food when that is more or there is no target.
 * @param {FoodDay} food
 * @returns {BarPart[]}
 */
export function barParts({ eaten_kcal, planned_kcal, target_kcal, left_kcal }) {
  const length = Math.max(eaten_kcal + planned_kcal, target_kcal ?? 0, 1);
  /** @type {BarPart[]} */
  const parts = [];
  // On a day still ahead the plan speaks for itself; "0 eaten" says nothing.
  if (eaten_kcal > 0 || planned_kcal === 0) {
    parts.push({ kind: "eaten", kcal: eaten_kcal, share: eaten_kcal / length });
  }
  if (planned_kcal > 0) {
    parts.push({ kind: "planned", kcal: planned_kcal, share: planned_kcal / length });
  }
  if (left_kcal !== null) {
    parts.push(
      left_kcal < 0
        ? { kind: "over", kcal: -left_kcal, share: 0 }
        : { kind: "left", kcal: left_kcal, share: left_kcal / length },
    );
  }
  return parts;
}

/**
 * What a planned dish's card says about calories.
 * @param {DishCalories} dish
 * @returns {string}
 */
export function dishLine({ kcal, is_estimate, is_eaten }) {
  const amount = formatKcal(kcal, is_estimate);
  return is_eaten ? `✓ Eaten · ${amount} kcal` : `${amount} kcal a portion`;
}

/**
 * "½ portion", "2 portions"; "" for exactly one, which needs no words.
 * @param {number} portions
 * @returns {string}
 */
export function portionLabel(portions) {
  const amount = formatPortion(portions);
  return amount === "" ? "" : `${amount} ${portions < 1 ? "portion" : "portions"}`;
}
