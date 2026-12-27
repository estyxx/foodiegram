// @ts-check

import { CATEGORY } from "../lib/categories.js";
import { el } from "../lib/dom.js";
import { Dot, categoryColors } from "./Dot.js";

/**
 * A Mediterranean category as a coloured chip. Colour never carries meaning
 * alone: the name always renders beside the dot.
 * @param {string} categoryKey
 * @param {{ small?: boolean }} [options] small is for cards.
 * @returns {HTMLSpanElement}
 */
export function CategoryChip(categoryKey, { small = false } = {}) {
  const tokens = CATEGORY[categoryKey];
  const chip = el("span", small ? "chip chip--small" : "chip");
  categoryColors(chip, tokens);
  chip.append(Dot({ ring: tokens?.ring }), el("span", "", tokens?.label ?? categoryKey));
  return chip;
}
