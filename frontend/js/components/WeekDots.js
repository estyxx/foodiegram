// @ts-check

import { el } from "../lib/dom.js";
import { weekDots, weekLine } from "../lib/exerciseCard.js";

const LETTERS = ["M", "T", "W", "T", "F", "S", "S"];

/**
 * The days moved this week: seven dots, with the count in words below.
 * @param {object} props
 * @param {string[]} props.activeDays ISO dates
 * @param {string} props.today ISO date
 * @returns {HTMLElement}
 */
export function WeekDots({ activeDays, today }) {
  const box = el("div", "week-dots");
  const row = el("div", "week-dots__row");
  // The sentence below says the same thing to a screen reader.
  row.setAttribute("aria-hidden", "true");
  weekDots(activeDays, today).forEach((dot, index) => {
    const day = el("span", "week-dots__day", LETTERS[index]);
    day.classList.toggle("week-dots__day--moved", dot.moved);
    day.classList.toggle("week-dots__day--today", dot.today);
    row.append(day);
  });
  box.append(row, el("p", "week-dots__line", weekLine(activeDays.length)));
  return box;
}
