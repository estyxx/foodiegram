// @ts-check

import { barParts, formatKcal } from "../lib/calories.js";
import { el } from "../lib/dom.js";

/** @typedef {import("../api/client.js").FoodDay} FoodDay */

/**
 * The day as one bar whose key is its numbers: eaten, still planned, left.
 * @param {FoodDay} food
 * @param {{ compact?: boolean }} [options] compact for a column of the board.
 * @returns {HTMLElement}
 */
export function DayCalories(food, { compact = false } = {}) {
  const box = el("div", "day-kcal");
  box.classList.toggle("day-kcal--compact", compact);
  const parts = barParts(food);

  const bar = el("div", "day-kcal__bar");
  // The numbers below say the same thing to a screen reader.
  bar.setAttribute("aria-hidden", "true");
  const key = el("ul", "day-kcal__key");
  key.setAttribute("aria-label", "Calories");
  for (const [position, { kind, kcal, share }] of parts.entries()) {
    if (share > 0) {
      const stretch = el("span", `day-kcal__part day-kcal__part--${kind}`);
      stretch.style.flexGrow = String(share);
      bar.append(stretch);
    }
    const item = el("li", `day-kcal__item day-kcal__item--${kind}`);
    item.append(el("b", "day-kcal__number", formatKcal(kcal)), position === 0 ? ` kcal ${kind}` : ` ${kind}`);
    key.append(item);
  }
  box.append(bar, key);

  if (!compact && food.uncounted_dishes > 0) {
    const dishes = food.uncounted_dishes === 1 ? "1 dish isn’t" : `${food.uncounted_dishes} dishes aren’t`;
    box.append(el("p", "day-kcal__hint", `${dishes} counted yet. Ask Claude for the calories.`));
  }
  if (!compact && food.target_kcal === null) {
    box.append(
      el("p", "day-kcal__hint", "No daily target yet. Tell Claude the number you want."),
    );
  }
  return box;
}
