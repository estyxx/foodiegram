// @ts-check

import { getPushKey } from "../api/client.js";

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

/** @type {Promise<unknown> | null} The permission prompt, while it is open. */
let asking = null;

/**
 * Ask for notification permission. Must run inside a tap: iOS only shows the
 * prompt for a user gesture.
 */
export function askPermission() {
  if (canPush() && Notification.permission === "default") {
    asking = Notification.requestPermission().catch(() => {});
  }
}

/** @type {Promise<PushSubscriptionJSON | null> | null} */
let subscribing = null;

/**
 * This browser's push subscription, made once per page. Waits for an open
 * permission prompt. Null when the person or the server has push off; that is
 * asked again next time, since either can change.
 * @returns {Promise<PushSubscriptionJSON | null>}
 */
export async function pushSubscription() {
  await asking;
  if (!canPush() || Notification.permission !== "granted") {
    return null;
  }
  subscribing ??= subscribe();
  try {
    const subscription = await subscribing;
    if (subscription === null) {
      subscribing = null;
    }
    return subscription;
  } catch (error) {
    subscribing = null;
    throw error;
  }
}

/** @returns {Promise<PushSubscriptionJSON | null>} */
async function subscribe() {
  const key = await getPushKey();
  if (key === null) {
    return null;
  }
  const registration = await navigator.serviceWorker.ready;
  const existing = await registration.pushManager.getSubscription();
  const subscription =
    existing ??
    (await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: keyBytes(key),
    }));
  return subscription.toJSON();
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
