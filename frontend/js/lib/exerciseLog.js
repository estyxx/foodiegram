// @ts-check

import { ApiError, getExerciseRoutine, getLoggedExercises, logExercise } from "../api/client.js";
import { PROGRAM_PAGES } from "./exercisePrograms.js";
import { mergedEntries } from "./exerciseRounds.js";
import { addDays, weekStartOf } from "./week.js";

/** @typedef {import("../api/client.js").ExerciseProgram} ExerciseProgram */
/** @typedef {import("../api/client.js").LoggedExercise} LoggedExercise */
/** @typedef {import("../api/client.js").RoutineCategory} RoutineCategory */
/** @typedef {import("./exerciseRounds.js").Picks} Picks */

/** The server refused the entry itself, so sending it again can never work. */
const UNPROCESSABLE = 422;

/**
 * @param {string} key
 * @returns {unknown} null when missing, broken or storage is blocked
 */
function read(key) {
  try {
    return JSON.parse(window.localStorage.getItem(key) ?? "null");
  } catch {
    return null;
  }
}

/**
 * @param {string} key
 * @param {unknown} value
 */
function write(key, value) {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Storage blocked: it lasts for this visit only.
  }
}

/**
 * The routine from the server, or the last copy when offline.
 * @param {ExerciseProgram} program
 * @returns {Promise<RoutineCategory[]>}
 */
export async function loadRoutine(program) {
  const key = PROGRAM_PAGES[program].storage.routine;
  try {
    const routine = await getExerciseRoutine(program);
    write(key, routine);
    return routine;
  } catch (error) {
    const cached = read(key);
    if (Array.isArray(cached)) {
      return cached;
    }
    throw error;
  }
}

/**
 * Today's position in each category. Every day starts again from the easiest.
 * @param {ExerciseProgram} program
 * @param {string} day ISO date
 * @returns {Picks}
 */
export function loadRotation(program, day) {
  const saved = /** @type {{ date?: string, rotation?: Picks } | null} */ (
    read(PROGRAM_PAGES[program].storage.rotation)
  );
  return saved?.date === day ? (saved.rotation ?? {}) : {};
}

/**
 * @param {ExerciseProgram} program
 * @param {string} day ISO date
 * @param {Picks} rotation
 */
export function saveRotation(program, day, rotation) {
  write(PROGRAM_PAGES[program].storage.rotation, { date: day, rotation });
}

/**
 * @typedef {object} ExerciseLog
 * @property {(entry: LoggedExercise) => void} add Keep a tap on the device.
 * @property {() => Promise<void>} flush Send what still waits.
 * @property {(day: string) => Promise<boolean>} refresh Read the week holding a
 *   day; false when it could not be read.
 * @property {(day: string) => LoggedExercise[]} week Everything known in the week
 *   holding a day.
 * @property {(day: string) => boolean} isLoaded Whether that week was ever read.
 * @property {() => number} waiting How many taps are not sent yet.
 */

/** @type {Map<ExerciseProgram, ExerciseLog>} */
const logs = new Map();

/**
 * One log per program for as long as the app is open: two of them would write
 * over each other's waiting taps.
 * @param {ExerciseProgram} program
 * @returns {ExerciseLog}
 */
export function exerciseLog(program) {
  const log = logs.get(program) ?? createLog(program);
  logs.set(program, log);
  return log;
}

/**
 * Each tap is saved on the device first and then sent, so a flaky connection
 * never loses one. Its client_id makes a second send harmless.
 * @param {ExerciseProgram} program
 * @returns {ExerciseLog}
 */
function createLog(program) {
  const key = PROGRAM_PAGES[program].storage.pending;
  const saved = read(key);
  /** @type {LoggedExercise[]} */
  const pending = Array.isArray(saved) ? saved : [];
  /** @type {Map<string, LoggedExercise[]>} confirmed entries by their Monday */
  const weeks = new Map();
  /** @type {Promise<void> | null} */
  let sending = null;

  /** @param {LoggedExercise} entry */
  function confirm(entry) {
    const week = weeks.get(weekStartOf(entry.done_on));
    if (week && !week.some((known) => known.client_id === entry.client_id)) {
      week.push(entry);
    }
  }

  async function send() {
    while (pending.length > 0) {
      try {
        confirm(await logExercise(pending[0]));
      } catch (error) {
        if (!(error instanceof ApiError && error.status === UNPROCESSABLE)) {
          // Offline or the server is unwell: keep it for the next try.
          return;
        }
        console.warn("exercise log rejected", pending[0]);
      }
      pending.shift();
      write(key, pending);
    }
  }

  function flush() {
    sending ??= send().finally(() => {
      sending = null;
    });
    return sending;
  }

  return {
    add(entry) {
      pending.push(entry);
      write(key, pending);
    },
    flush,
    async refresh(day) {
      const start = weekStartOf(day);
      try {
        const days = { start, end: addDays(start, 6) };
        const rows = await getLoggedExercises(program, days);
        // A tap confirmed while this was on its way may be missing from it.
        weeks.set(start, mergedEntries(rows, weeks.get(start) ?? [], days));
        return true;
      } catch {
        return false;
      }
    },
    week(day) {
      const start = weekStartOf(day);
      return mergedEntries(weeks.get(start) ?? [], pending, { start, end: addDays(start, 6) });
    },
    isLoaded: (day) => weeks.has(weekStartOf(day)),
    waiting: () => pending.length,
  };
}
