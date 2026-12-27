// @ts-check

import { el } from "../lib/dom.js";
import { IconButton } from "./IconButton.js";

/**
 * @typedef {object} WeekStepperView
 * @property {HTMLElement} element
 * @property {HTMLButtonElement} previous
 * @property {HTMLButtonElement} next
 * @property {(text: string) => void} setRange Show, and announce, the week.
 */

/**
 * The dates of a week between two arrows that move to the weeks around it.
 * @param {object} props
 * @param {() => void} props.onPrevious
 * @param {() => void} props.onNext
 * @returns {WeekStepperView}
 */
export function WeekStepper({ onPrevious, onNext }) {
  const element = el("div", "week-stepper");
  element.setAttribute("role", "group");
  element.setAttribute("aria-label", "Week");
  const range = el("span", "week-stepper__range");
  range.setAttribute("aria-live", "polite");
  const previous = IconButton({ glyph: "‹", name: "Previous week", onClick: onPrevious });
  const next = IconButton({ glyph: "›", name: "Next week", onClick: onNext });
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
