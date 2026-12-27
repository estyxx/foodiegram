// @ts-check

import { formatKcal, portionLabel } from "../lib/calories.js";
import { el } from "../lib/dom.js";

/** @typedef {import("../api/client.js").FoodEntry} FoodEntry */

/**
 * Food eaten that was not on the plan, each with its calories.
 * @param {FoodEntry[]} entries
 * @returns {HTMLElement}
 */
export function FoodList(entries) {
  const list = el("ul", "food-list");
  for (const entry of entries) {
    const row = el("li", "food-list__row");
    const words = el("span", "food-list__words", entry.name);
    const portions = portionLabel(entry.portions);
    if (portions) {
      words.append(el("span", "food-list__portions", ` ${portions}`));
    }
    row.append(
      words,
      el("span", "food-list__kcal", formatKcal(entry.kcal, entry.is_estimate)),
    );
    list.append(row);
  }
  return list;
}
