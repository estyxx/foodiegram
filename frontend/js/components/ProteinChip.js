// @ts-check

import { CATEGORY } from "../lib/categories.js";
import { el } from "../lib/dom.js";
import { formatPortion, portionWords } from "../lib/format.js";
import { Dot, categoryColors } from "./Dot.js";

/** @typedef {import("../api/client.js").CategoryServing} CategoryServing */

/**
 * A protein chip for the plan: the category, and the portion it counts for
 * when that is not a whole one ("½ Legumes").
 * @param {CategoryServing} serving
 * @returns {HTMLSpanElement}
 */
export function ProteinChip(serving) {
  const tokens = CATEGORY[serving.category];
  const label = tokens?.label ?? serving.category;

  const chip = el("span", "chip chip--small");
  categoryColors(chip, tokens);
  chip.append(Dot({ ring: tokens?.ring }));

  const portion = formatPortion(serving.servings);
  if (portion) {
    // The mono face cannot draw ½ legibly at chip size; Manrope can.
    const fraction = el("span", "chip__portion", portion);
    fraction.setAttribute("aria-hidden", "true");
    chip.append(fraction);
  }

  const text = el("span", "", label);
  text.setAttribute("aria-hidden", "true");

  // aria-label on a plain span is not reliably read, so the spoken form
  // ("half portion Legumes") rides in hidden text instead.
  const words = portionWords(serving.servings);
  chip.append(text, el("span", "visually-hidden", words ? `${words} ${label}` : label));
  return chip;
}

/**
 * The chips row for a recipe, or null when it tracks no protein (the row is
 * left out entirely rather than shown empty).
 * @param {CategoryServing[]} servings
 * @returns {HTMLElement | null}
 */
export function ProteinChips(servings) {
  const tracked = servings.filter((serving) => serving.servings > 0);
  if (tracked.length === 0) {
    return null;
  }
  const row = el("div", "chip-row");
  row.append(...tracked.map(ProteinChip));
  return row;
}
