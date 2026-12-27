// @ts-check

import { el } from "../lib/dom.js";
import { exerciseCount, groupByExercise } from "../lib/exerciseRounds.js";
import { addDays, weekDays } from "../lib/week.js";
import { Button } from "./Button.js";
import { Dot } from "./Dot.js";
import { StateMessage } from "./StateMessage.js";
import { WeekStepper } from "./WeekStepper.js";

/** @typedef {import("../api/client.js").LoggedExercise} LoggedExercise */
/** @typedef {import("../api/client.js").RoutineCategory} RoutineCategory */

/** A day with one exercise still needs a bar tall enough to see. */
const SHORTEST_BAR = 8;

/**
 * @param {string} day ISO date
 * @param {Intl.DateTimeFormatOptions} options
 * @returns {string}
 */
function dayLabel(day, options) {
  return new Date(`${day}T00:00:00`).toLocaleDateString("it-IT", options);
}

/**
 * What was done today, one line per exercise with its times.
 * @param {object} props
 * @param {LoggedExercise[]} props.entries
 * @param {string} props.today ISO date
 * @param {RoutineCategory[]} props.routine
 * @returns {HTMLElement}
 */
export function TodayProgress({ entries, today, routine }) {
  const section = el("section", "progress-card");
  section.append(
    el("h2", "progress-card__title", "Oggi"),
    el(
      "p",
      "progress-card__hint",
      dayLabel(today, { weekday: "long", day: "numeric", month: "long" }),
    ),
  );
  if (entries.length === 0) {
    section.append(StateMessage("Ancora niente oggi. Un giro breve dura ~2 minuti.", "note"));
    return section;
  }
  section.append(el("p", "progress-card__total", exerciseCount(entries.length)));
  const list = el("ul", "progress-card__list");
  for (const { name, category, times } of groupByExercise(entries)) {
    const row = el("li", "progress-card__row");
    const color = routine.find((known) => known.name === category)?.color;
    if (color) {
      row.style.setProperty("--dot", color);
    }
    const clock = times.map((time) =>
      new Date(time).toLocaleTimeString("it-IT", { hour: "2-digit", minute: "2-digit" }),
    );
    row.append(
      Dot(),
      el("span", "", name),
      el("b", "", `×${times.length}`),
      el("span", "progress-card__times", clock.join(" · ")),
    );
    list.append(row);
  }
  section.append(list);
  return section;
}

/**
 * One bar per day, Monday first.
 * @param {LoggedExercise[]} entries
 * @param {string} weekStart
 * @param {string} today
 * @returns {HTMLElement}
 */
function dayBars(entries, weekStart, today) {
  const days = weekDays(weekStart).map((day) => ({
    day,
    count: entries.filter((entry) => entry.done_on === day).length,
  }));
  const most = Math.max(1, ...days.map(({ count }) => count));
  const bars = el("ul", "day-bars");
  for (const { day, count } of days) {
    const item = el("li", "day-bars__day");
    item.classList.toggle("day-bars__day--today", day === today);
    item.classList.toggle("day-bars__day--future", day > today);
    const track = el("span", "day-bars__track");
    const fill = el("span", "day-bars__fill");
    fill.style.height =
      count === 0 ? "0" : `${Math.max(SHORTEST_BAR, Math.round((count / most) * 100))}%`;
    track.append(fill);
    const letter = el("span", "", dayLabel(day, { weekday: "narrow" }));
    letter.setAttribute("aria-hidden", "true");
    const number = el("span", "day-bars__count", count > 0 ? String(count) : "");
    number.setAttribute("aria-hidden", "true");
    const spoken = `${dayLabel(day, { weekday: "long" })}: ${count}`;
    item.append(number, track, letter, el("span", "visually-hidden", spoken));
    bars.append(item);
  }
  return bars;
}

/**
 * One bar per category.
 * @param {LoggedExercise[]} entries
 * @param {RoutineCategory[]} routine
 * @returns {HTMLElement}
 */
function categoryBars(entries, routine) {
  const counts = routine.map(({ name, color }) => ({
    name,
    color,
    count: entries.filter((entry) => entry.category === name).length,
  }));
  const most = Math.max(1, ...counts.map(({ count }) => count));
  const list = el("ul", "category-bars");
  for (const { name, color, count } of counts) {
    const row = el("li", "category-bars__row");
    const track = el("span", "category-bars__track");
    const fill = el("span", "category-bars__fill");
    fill.style.width = `${Math.round((count / most) * 100)}%`;
    fill.style.backgroundColor = color;
    track.append(fill);
    row.append(el("span", "", name), track, el("b", "", String(count)));
    list.append(row);
  }
  return list;
}

/**
 * @param {number} weeksBack
 * @returns {string}
 */
function weekTitle(weeksBack) {
  if (weeksBack === 0) {
    return "Questa settimana";
  }
  return weeksBack === 1 ? "Settimana scorsa" : `${weeksBack} settimane fa`;
}

/**
 * A whole week: how much each day, and in which categories.
 * @param {object} props
 * @param {LoggedExercise[]} props.entries
 * @param {string} props.weekStart
 * @param {string} props.today
 * @param {number} props.weeksBack
 * @param {"ready" | "loading" | "failed"} props.status "failed" with older numbers
 *   on screen still says so.
 * @param {boolean} props.known Whether this week was ever read.
 * @param {RoutineCategory[]} props.routine
 * @param {(weeksBack: number) => void} props.onWeek
 * @returns {HTMLElement}
 */
export function WeekProgress({
  entries,
  weekStart,
  today,
  weeksBack,
  status,
  known,
  routine,
  onWeek,
}) {
  const section = el("section", "progress-card");
  const stepper = WeekStepper({
    onPrevious: () => onWeek(weeksBack + 1),
    onNext: () => onWeek(weeksBack - 1),
  });
  stepper.element.setAttribute("aria-label", "Settimana");
  stepper.previous.setAttribute("aria-label", "Settimana precedente");
  stepper.next.setAttribute("aria-label", "Settimana successiva");
  stepper.next.disabled = weeksBack === 0;
  /** @type {Intl.DateTimeFormatOptions} */
  const short = { day: "numeric", month: "short" };
  stepper.setRange(`${dayLabel(weekStart, short)} – ${dayLabel(addDays(weekStart, 6), short)}`);

  section.append(el("h2", "progress-card__title", weekTitle(weeksBack)), stepper.element);
  if (weeksBack > 0) {
    section.append(
      Button({ label: "Torna a questa settimana", kind: "quiet", onClick: () => onWeek(0) }),
    );
  }

  const activeDays = new Set(entries.map((entry) => entry.done_on)).size;
  const total = `${exerciseCount(entries.length)} · ${activeDays} ${activeDays === 1 ? "giorno" : "giorni"} su 7`;
  // Never show a made-up zero for a week that could not be read.
  const missing = status === "failed" ? "Dati non disponibili" : "Carico…";
  section.append(
    el("p", "progress-card__total", known ? total : missing),
    dayBars(entries, weekStart, today),
    categoryBars(entries, routine),
  );
  if (status === "failed") {
    section.append(
      StateMessage("Non riesco a caricare questa settimana dal server. Riprova tra poco.", "error"),
    );
  }
  return section;
}
