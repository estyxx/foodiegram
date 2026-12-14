// @ts-check

/** @typedef {import("./cookingSession.js").CookSession} CookSession */
/** @typedef {import("./cookingSession.js").CookTimer} CookTimer */

/** The localStorage key holding the one cooking session. */
export const STORAGE_KEY = "dispensa.cooking";

/** A session left alone this long is a past meal, not one to resume. */
export const STALE_MS = 12 * 60 * 60 * 1000;

const MINUTE_MS = 60_000;

/**
 * The JSON shape stored: the session with its Set as an array, and when it was saved.
 * @typedef {Omit<CookSession, "checked"> & { checked: number[], savedAt: number }} StoredSession
 */

/**
 * @param {CookSession} session
 * @param {number} now epoch ms
 * @returns {string}
 */
export function serializeSession(session, now) {
  /** @type {StoredSession} */
  const stored = { ...session, checked: [...session.checked], savedAt: now };
  return JSON.stringify(stored);
}

/**
 * Rebuild a saved session after a reload or the phone locking. A timer whose end
 * passed meanwhile comes back finished, remembering when it ended. The session
 * comes back closed, so the corner pill offers it instead of covering the page.
 * Anything unreadable or stale is dropped (empty beats wrong).
 * @param {string | null} raw
 * @param {number} now epoch ms
 * @returns {CookSession | null}
 */
export function restoreSession(raw, now) {
  if (!raw) {
    return null;
  }
  /** @type {StoredSession} */
  let stored;
  try {
    stored = JSON.parse(raw);
  } catch {
    return null;
  }
  if (
    typeof stored !== "object" ||
    stored === null ||
    typeof stored.savedAt !== "number" ||
    now - stored.savedAt > STALE_MS ||
    !Array.isArray(stored.timers) ||
    !Array.isArray(stored.checked) ||
    typeof stored.recipe?.code !== "string"
  ) {
    return null;
  }
  const { savedAt: _savedAt, ...rest } = stored;
  return {
    ...rest,
    checked: new Set(stored.checked),
    timers: stored.timers.map((t) => settleTimer(t, now)),
    open: false,
  };
}

/**
 * A running timer that ended while the page was gone becomes a finished one.
 * @param {CookTimer} timer
 * @param {number} now
 * @returns {CookTimer}
 */
export function settleTimer(timer, now) {
  if (!timer.running || timer.endAt > now) {
    return timer;
  }
  return { ...timer, running: false, done: true, remaining: 0, endedAt: timer.endAt };
}

/**
 * "Time’s up" for a timer that just rang, "Finished 4 min ago" for one that
 * ended while the app was closed.
 * @param {CookTimer} timer
 * @param {number} now
 * @returns {string}
 */
export function doneText(timer, now) {
  const minutes = Math.floor((now - (timer.endedAt ?? now)) / MINUTE_MS);
  return minutes < 1 ? "Time’s up" : `Finished ${minutes} min ago`;
}

/**
 * The next free number for "t{n}" timer ids, so restored ids never collide.
 * @param {CookTimer[]} timers
 * @returns {number}
 */
export function highestTimerNumber(timers) {
  return timers.reduce((top, t) => {
    const n = Number.parseInt(t.id.slice(1), 10);
    return Number.isNaN(n) ? top : Math.max(top, n);
  }, 0);
}
