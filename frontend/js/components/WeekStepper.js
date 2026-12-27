// @ts-check

import { el } from "../lib/dom.js";
import { capitalise } from "../lib/format.js";
import { IconButton } from "./IconButton.js";

/**
 * @typedef {object} WeekStepperView
 * @property {HTMLElement} element
 * @property {HTMLButtonElement} previous
 * @property {HTMLButtonElement} next
 * @property {(text: string) => void} setRange Show, and announce, the dates.
 */

/**
 * The dates of a week (or a day) between two arrows that move to the ones around it.
 * @param {object} props
 * @param {"week" | "day"} [props.unit]
 * @param {() => void} props.onPrevious
 * @param {() => void} props.onNext
 * @returns {WeekStepperView}
 */
export function WeekStepper({ unit = "week", onPrevious, onNext }) {
  const element = el("div", "week-stepper");
  element.setAttribute("role", "group");
  element.setAttribute("aria-label", capitalise(unit));
  const range = el("span", "week-stepper__range");
  range.setAttribute("aria-live", "polite");
  const previous = IconButton({ glyph: "‹", name: `Previous ${unit}`, onClick: onPrevious });
  const next = IconButton({ glyph: "›", name: `Next ${unit}`, onClick: onNext });
  element.append(previous, range, next);
  return {
    element,
    previous,
    next,
    setRange(text) {
      range.textContent = text;
    },
  };
}
