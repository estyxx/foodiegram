// @ts-check

/** @typedef {import("./cookingSession.js").CookTimer} CookTimer */

/**
 * @typedef {object} AlertChanges
 * @property {{ id: string, label: string, seconds: number }[]} schedule
 * @property {string[]} cancel
 */

/**
 * Which server pushes to (re)schedule or cancel after the timers changed.
 * A running timer whose end moved (started, resumed, +1 min) is scheduled; one
 * that stopped running or was removed is cancelled. A timer that rang in the page
 * is left alone: its push is due at the same moment and is the one heard when
 * the phone is locked.
 * @param {CookTimer[]} before
 * @param {CookTimer[]} after
 * @param {number} now epoch ms
 * @returns {AlertChanges}
 */
export function alertChanges(before, after, now) {
  const previous = new Map(before.map((t) => [t.id, t]));
  /** @type {AlertChanges} */
  const changes = { schedule: [], cancel: [] };
  for (const timer of after) {
    const old = previous.get(timer.id);
    previous.delete(timer.id);
    if (!timer.pushId) {
      continue;
    }
    if (timer.running && (!old?.running || old.endAt !== timer.endAt)) {
      const seconds = (timer.endAt - now) / 1000;
      if (seconds > 0) {
        changes.schedule.push({ id: timer.pushId, label: timer.label, seconds });
      }
    } else if (old?.running && !timer.running && !timer.done) {
      changes.cancel.push(timer.pushId);
    }
  }
  for (const gone of previous.values()) {
    if (gone.pushId && gone.running) {
      changes.cancel.push(gone.pushId);
    }
  }
  return changes;
}

/**
 * The base64url VAPID key as the bytes PushManager.subscribe wants.
 * @param {string} key
 * @returns {Uint8Array<ArrayBuffer>}
 */
export function keyBytes(key) {
  const padded = `${key}${"=".repeat((4 - (key.length % 4)) % 4)}`;
  const binary = atob(padded.replaceAll("-", "+").replaceAll("_", "/"));
  return Uint8Array.from(binary, (char) => char.charCodeAt(0));
}
