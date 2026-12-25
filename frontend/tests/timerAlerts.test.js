import assert from "node:assert/strict";
import { test } from "node:test";

import { keyBytes } from "../js/lib/push.js";
import { alertChanges } from "../js/lib/timerAlerts.js";

const NOW = 1_800_000_000_000;

/**
 * @param {Partial<import("../js/lib/cookingSession.js").CookTimer>} over
 * @returns {import("../js/lib/cookingSession.js").CookTimer}
 */
function timer(over) {
  return {
    id: "t1",
    key: "t1",
    label: "Pasta",
    step: null,
    total: 600,
    remaining: 600,
    endAt: NOW + 600_000,
    running: true,
    done: false,
    endedAt: null,
    pushId: "p1",
    ...over,
  };
}

test("a new running timer schedules its push", () => {
  assert.deepEqual(alertChanges([], [timer({})], NOW), {
    schedule: [{ id: "p1", label: "Pasta", endAt: NOW + 600_000 }],
    cancel: [],
  });
});

test("a paused timer cancels its push and resuming schedules it again", () => {
  const running = timer({});
  const paused = timer({ running: false, remaining: 300 });
  assert.deepEqual(alertChanges([running], [paused], NOW), { schedule: [], cancel: ["p1"] });
  const resumed = timer({ endAt: NOW + 300_000 });
  assert.deepEqual(alertChanges([paused], [resumed], NOW).schedule, [
    { id: "p1", label: "Pasta", endAt: NOW + 300_000 },
  ]);
});

test("a minute more moves the push", () => {
  const later = timer({ endAt: NOW + 660_000 });
  assert.equal(alertChanges([timer({})], [later], NOW).schedule[0].endAt, NOW + 660_000);
});

test("removing a running timer cancels; a rung or untouched one changes nothing", () => {
  assert.deepEqual(alertChanges([timer({})], [], NOW).cancel, ["p1"]);
  const rang = timer({ running: false, done: true, remaining: 0 });
  assert.deepEqual(alertChanges([timer({})], [rang], NOW), { schedule: [], cancel: [] });
  assert.deepEqual(alertChanges([rang], [], NOW), { schedule: [], cancel: [] });
  assert.deepEqual(alertChanges([timer({})], [timer({})], NOW), { schedule: [], cancel: [] });
});

test("timers restored from before push existed are left alone", () => {
  const old = timer({ pushId: undefined });
  assert.deepEqual(alertChanges([], [old], NOW), { schedule: [], cancel: [] });
});

test("the VAPID key decodes from base64url to its 65 bytes", () => {
  const key = `B${"A".repeat(84)}_-`;
  const bytes = keyBytes(key);
  assert.equal(bytes.length, 65);
  assert.equal(bytes[0], 4);
});
