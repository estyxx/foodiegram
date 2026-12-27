// @ts-check

import { el } from "../lib/dom.js";

/** @typedef {import("../lib/categories.js").CategoryTokens} CategoryTokens */

/**
 * The colour swatch of a food category, always beside its name. It takes its
 * colour from the --dot property of whatever holds it.
 * @param {{ ring?: boolean }} [options] ring draws an outline, for the second
 *   category of a shared hue.
 * @returns {HTMLSpanElement}
 */
export function Dot({ ring = false } = {}) {
  const dot = el("span", ring ? "dot dot--ring" : "dot");
  dot.setAttribute("aria-hidden", "true");
  return dot;
}

/**
 * Set a category's colours on an element, for the chip styles and dots inside
 * it. An unknown category gets neutral ones.
 * @param {HTMLElement} element
 * @param {CategoryTokens | undefined} tokens
 */
export function categoryColors(element, tokens) {
  const { style } = element;
  style.setProperty("--chip-bg", tokens ? `var(${tokens.bg})` : "var(--surface-tint)");
  style.setProperty("--chip-fg", tokens ? `var(${tokens.fg})` : "var(--ink-muted)");
  style.setProperty("--dot", tokens ? `var(${tokens.dot})` : "var(--ink-faint)");
}
