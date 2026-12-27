// @ts-check

import { formatKcal, mealGroups, portionLabel } from "../lib/calories.js";
import { el } from "../lib/dom.js";

/** @typedef {import("../api/client.js").FoodEntry} FoodEntry */

/**
 * @param {FoodEntry} entry
 * @returns {HTMLElement}
 */
function foodRow(entry) {
  const row = el("li", "food-list__row");
  const words = el("div", "food-list__words");
  if (entry.recipe_code === null) {
    words.append(el("span", "food-list__name", entry.name));
  } else {
    const link = el("a", "food-list__name", entry.name);
    link.href = `#recipe/${entry.recipe_code}`;
    words.append(link);
  }
  const portions = portionLabel(entry.portions);
  if (portions) {
    words.append(el("span", "food-list__portions", portions));
  }
  row.append(
    words,
    el("span", "food-list__kcal", formatKcal(entry.kcal, entry.is_estimate)),
  );
  return row;
}

/**
 * What was eaten, meal by meal, each with its calories.
 * @param {FoodEntry[]} entries
 * @returns {HTMLElement}
 */
export function FoodList(entries) {
  const box = el("div", "food-list");
  for (const group of mealGroups(entries)) {
    const meal = el("section", "food-list__meal");
    const head = el("div", "food-list__head");
    head.append(
      el("h2", "food-list__title", group.title),
      el("span", "food-list__kcal", formatKcal(group.kcal, group.isEstimate)),
    );
    const list = el("ul", "food-list__rows");
    list.append(...group.entries.map(foodRow));
    meal.append(head, list);
    box.append(meal);
  }
  return box;
}
