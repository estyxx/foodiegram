// @ts-check

import { formatKcal, targetLine, targetShare } from "../lib/calories.js";
import { el } from "../lib/dom.js";

/** @typedef {import("../api/client.js").CalorieDay} CalorieDay */

/**
 * The day's total, with a bar towards the target when there is one.
 * @param {CalorieDay} day
 * @returns {HTMLElement}
 */
export function CalorieSummary(day) {
  const box = el("section", "calorie-summary");
  box.setAttribute("aria-label", "Total");
  const isEstimate = day.entries.some((entry) => entry.is_estimate);
  const total = el("p", "calorie-summary__total", formatKcal(day.total_kcal, isEstimate));
  total.append(el("span", "calorie-summary__unit", " kcal"));
  box.append(total);
  if (day.target_kcal !== null) {
    const track = el("div", "calorie-summary__track");
    // The sentence below says the same thing to a screen reader.
    track.setAttribute("aria-hidden", "true");
    const fill = el("div", "calorie-summary__fill");
    fill.style.width = `${targetShare(day) * 100}%`;
    track.append(fill);
    box.append(track);
  }
  box.append(el("p", "calorie-summary__line", targetLine(day)));
  return box;
}
