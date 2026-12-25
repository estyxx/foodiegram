import assert from "node:assert/strict";
import { test } from "node:test";

import {
  STALE_MS,
  doneText,
  highestTimerNumber,
  restoreSession,
  serializeSession,
  settleTimer,
} from "../js/lib/cookingPersist.js";

const NOW = 1_800_000_000_000;
const MINUTE = 60_000;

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
    endAt: NOW + 10 * MINUTE,
    running: true,
    done: false,
    endedAt: null,
    ...over,
  };
}

/** @returns {import("../js/lib/cookingSession.js").CookSession} */
function session(timers = [timer({})]) {
  return {
    recipe: /** @type {any} */ ({ code: "ABC", instructions: ["Boil"] }),
    ratio: 1,
    step: 0,
    finished: false,
    checked: new Set([2]),
    timers,
    open: true,
  };
}

test("a saved session comes back closed, with its ticks and timers", () => {
  const back = restoreSession(serializeSession(session(), NOW), NOW + MINUTE);
  assert.ok(back);
  assert.equal(back.open, false);
  assert.deepEqual([...back.checked], [2]);
  assert.equal(back.timers[0].running, true);
});

test("a timer that ended while the page was gone comes back finished", () => {
  const saved = serializeSession(session(), NOW);
  const back = restoreSession(saved, NOW + 14 * MINUTE);
  assert.ok(back);
  const [t] = back.timers;
  assert.equal(t.done, true);
  assert.equal(t.running, false);
  assert.equal(t.endedAt, NOW + 10 * MINUTE);
  assert.equal(doneText(t, NOW + 14 * MINUTE), "Finished 4 min ago");
});

test("a paused timer stays paused however long the page was gone", () => {
  const paused = timer({ running: false, remaining: 120 });
  const back = restoreSession(serializeSession(session([paused]), NOW), NOW + 60 * MINUTE);
  assert.ok(back);
  assert.equal(back.timers[0].remaining, 120);
  assert.equal(back.timers[0].done, false);
});

test("stale, empty or broken storage restores nothing", () => {
  assert.equal(restoreSession(null, NOW), null);
  assert.equal(restoreSession("{not json", NOW), null);
  assert.equal(restoreSession('{"savedAt": 1}', NOW), null);
  const old = serializeSession(session(), NOW);
  assert.equal(restoreSession(old, NOW + STALE_MS + 1), null);
});

test("a timer that just rang says time's up", () => {
  const rang = settleTimer(timer({}), NOW + 10 * MINUTE);
  assert.equal(doneText(rang, NOW + 10 * MINUTE + 20_000), "Time’s up");
});

test("new timer ids continue after the restored ones", () => {
  assert.equal(highestTimerNumber([timer({ id: "t3" }), timer({ id: "t11" })]), 11);
  assert.equal(highestTimerNumber([]), 0);
});
