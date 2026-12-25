// @ts-check

import { deleteTimerAlert, putTimerAlert } from "../api/client.js";
import { pushSubscription } from "./push.js";
import { alertChanges } from "./timerAlerts.js";

/** @typedef {import("./cookingSession.js").CookTimer} CookTimer */

/** Requests go out one at a time, so a cancel never overtakes its schedule. */
let queue = Promise.resolve();

/**
 * Tell the server which "time's up" pushes to send or forget after a change.
 * Failures are ignored: push is a bonus on top of the in-page chime.
 * @param {CookTimer[]} before
 * @param {CookTimer[]} after
 */
export function syncTimerAlerts(before, after) {
  const { schedule, cancel } = alertChanges(before, after, Date.now());
  for (const id of cancel) {
    enqueue(() => deleteTimerAlert(id));
  }
  for (const { id, label, endAt } of schedule) {
    enqueue(async () => {
      const subscription = await pushSubscription();
      // Counted only now: the permission prompt may have been open a while.
      const seconds = (endAt - Date.now()) / 1000;
      if (subscription !== null && seconds > 0) {
        await putTimerAlert(id, subscription, label, seconds);
      }
    });
  }
}

/** @param {() => Promise<void>} request */
function enqueue(request) {
  queue = queue.then(request).catch(() => {});
}
