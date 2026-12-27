// @ts-check

import { mondayOf, weekDays } from "./week.js";

/** @typedef {import("../api/client.js").ExerciseCard} ExerciseCard */

/**
 * @typedef {object} WeekDot
 * @property {string} day ISO date
 * @property {boolean} moved whether an exercise was logged that day
 * @property {boolean} today
 */

/**
 * This week as seven dots, Monday first.
 * @param {string[]} activeDays ISO dates with an exercise logged
 * @param {string} today ISO date
 * @returns {WeekDot[]}
 */
export function weekDots(activeDays, today) {
  const active = new Set(activeDays);
  return weekDays(mondayOf(new Date(`${today}T00:00:00`))).map((day) => ({
    day,
    moved: active.has(day),
    today: day === today,
  }));
}

/**
 * The week in words. Counts days, never a streak: a missed day costs nothing.
 * @param {number} days
 * @returns {string}
 */
export function weekLine(days) {
  if (days === 0) {
    return "Nothing yet this week. One is enough to start.";
  }
  return days === 1 ? "You moved 1 day this week." : `You moved ${days} days this week.`;
}

/**
 * The days with an exercise once today's is logged.
 * @param {string[]} activeDays
 * @param {string} today ISO date
 * @returns {string[]}
 */
export function withToday(activeDays, today) {
  return activeDays.includes(today) ? activeDays : [...activeDays, today];
}

/**
 * The body that logs a card as done. The id is minted once per card, so a
 * retry after a lost answer never counts twice.
 * @param {Pick<ExerciseCard, "exercise_id" | "exercise" | "program" | "category">} card
 * @param {{ clientId: string, today: string, now: Date }} moment
 * @returns {import("../api/client.js").LoggedExercise}
 */
export function completion(card, { clientId, today, now }) {
  return {
    client_id: clientId,
    exercise_id: card.exercise_id,
    exercise: card.exercise,
    program: card.program,
    category: card.category,
    done_on: today,
    completed_at: now.toISOString(),
  };
}

/**
 * An hour as the clock shows it, e.g. "09:00".
 * @param {number} hour 0 to 24
 * @returns {string}
 */
export function hourLabel(hour) {
  return `${String(hour).padStart(2, "0")}:00`;
}
