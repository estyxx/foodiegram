// @ts-check

import { formatPortion } from "./format.js";

/** @typedef {import("../api/client.js").CalorieDay} CalorieDay */
/** @typedef {import("../api/client.js").FoodEntry} FoodEntry */

const NUMBER = new Intl.NumberFormat("en-GB");

/** The meals in the order of a day, with their headings. */
const MEALS = /** @type {const} */ ([
  ["breakfast", "Breakfast"],
  ["lunch", "Lunch"],
  ["dinner", "Dinner"],
  ["snack", "Snacks"],
]);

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
 * The sentence under the day's total.
 * @param {CalorieDay} day
 * @returns {string}
 */
export function targetLine({ target_kcal, left_kcal }) {
  if (target_kcal === null || left_kcal === null) {
    return "No daily target yet. Tell Claude the number you want.";
  }
  const target = formatKcal(target_kcal);
  if (left_kcal < 0) {
    return `${formatKcal(-left_kcal)} over your target of ${target}`;
  }
  return `${formatKcal(left_kcal)} left of ${target}`;
}

/**
 * How full the bar is, 0 to 1; a day past its target stays at 1.
 * @param {CalorieDay} day
 * @returns {number}
 */
export function targetShare({ total_kcal, target_kcal }) {
  return target_kcal === null ? 0 : Math.min(total_kcal / target_kcal, 1);
}

/**
 * The day's food under its meals, skipping meals with nothing in them.
 * @param {FoodEntry[]} entries
 * @returns {{ title: string, kcal: number, isEstimate: boolean, entries: FoodEntry[] }[]}
 */
export function mealGroups(entries) {
  return MEALS.map(([meal, title]) => {
    const eaten = entries.filter((entry) => entry.meal === meal);
    return {
      title,
      kcal: eaten.reduce((sum, entry) => sum + entry.kcal, 0),
      isEstimate: eaten.some((entry) => entry.is_estimate),
      entries: eaten,
    };
  }).filter((group) => group.entries.length > 0);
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
