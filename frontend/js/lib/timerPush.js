// @ts-check

import { deleteTimerAlert, getPushKey, putTimerAlert } from "../api/client.js";
import { alertChanges, keyBytes } from "./timerAlerts.js";

/** @typedef {import("./cookingSession.js").CookTimer} CookTimer */

/**
 * Whether this browser can get a push while the app is closed. On iPhone that
 * means the app was added to the Home Screen (iOS 16.4 and later).
 * @returns {boolean}
 */
export function canPush() {
  return (
    "serviceWorker" in navigator && "PushManager" in window && "Notification" in window
  );
}

/**
 * Ask for notification permission. Must run inside the tap that starts a timer:
 * iOS only shows the prompt for a user gesture.
 */
export function askPermission() {
  if (canPush() && Notification.permission === "default") {
    Notification.requestPermission().catch(() => {});
  }
}

/** @type {Promise<PushSubscriptionJSON | null> | null} */
let subscribing = null;

/**
 * This browser's push subscription, made once per page.
 * @returns {Promise<PushSubscriptionJSON | null>}
 */
function subscription() {
  subscribing ??= (async () => {
    if (!canPush() || Notification.permission !== "granted") {
      return null;
    }
    const key = await getPushKey();
    if (key === null) {
      return null;
    }
    const registration = await navigator.serviceWorker.ready;
    const existing = await registration.pushManager.getSubscription();
    const sub =
      existing ??
      (await registration.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: keyBytes(key),
      }));
    return sub.toJSON();
  })().catch(() => {
    // Push is a bonus on top of the in-page chime: any failure only loses it.
    subscribing = null;
    return null;
  });
  return subscribing;
}

/**
 * Tell the server which "time's up" pushes to send or forget after a change.
 * Failures are ignored: the timer still rings while the page is open.
 * @param {CookTimer[]} before
 * @param {CookTimer[]} after
 */
export function syncTimerAlerts(before, after) {
  const { schedule, cancel } = alertChanges(before, after, Date.now());
  for (const id of cancel) {
    deleteTimerAlert(id).catch(() => {});
  }
  if (schedule.length === 0) {
    return;
  }
  subscription()
    .then((sub) => {
      if (sub === null) {
        return;
      }
      for (const alert of schedule) {
        putTimerAlert(alert.id, sub, alert.label, alert.seconds).catch(() => {});
      }
    })
    .catch(() => {});
}
