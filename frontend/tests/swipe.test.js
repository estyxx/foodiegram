import assert from "node:assert/strict";
import { test } from "node:test";

import {
  SWIPE_LOW_PX,
  SWIPE_REVEAL_PX,
  swipeAxis,
  swipeOffset,
  swipeOutcome,
} from "../js/lib/swipe.js";

const WIDTH = 360;

test("swipeAxis waits until the touch has moved far enough to tell", () => {
  assert.equal(swipeAxis(4, 3), null);
  assert.equal(swipeAxis(-20, 5), "x");
  assert.equal(swipeAxis(6, 30), "y");
});

test("swipeOffset slides a short way right, and never past the row's width", () => {
  assert.equal(swipeOffset(40, false, WIDTH), 40);
  assert.equal(swipeOffset(900, false, WIDTH), 120);
  assert.equal(swipeOffset(-50, false, WIDTH), -50);
  assert.equal(swipeOffset(-900, false, WIDTH), -WIDTH);
});

test("swipeOffset starts from the open position when the row was open", () => {
  assert.equal(swipeOffset(0, true, WIDTH), -SWIPE_REVEAL_PX);
  assert.equal(swipeOffset(SWIPE_REVEAL_PX + 10, true, WIDTH), 0);
  assert.equal(swipeOffset(SWIPE_REVEAL_PX + 200, true, WIDTH), 0);
});

test("swipeOutcome marks low only past the mark on the right", () => {
  assert.equal(swipeOutcome(SWIPE_LOW_PX, WIDTH), "low");
  assert.equal(swipeOutcome(SWIPE_LOW_PX - 1, WIDTH), "closed");
});

test("swipeOutcome slides back, stays open, or removes", () => {
  assert.equal(swipeOutcome(-20, WIDTH), "closed");
  assert.equal(swipeOutcome(-SWIPE_REVEAL_PX / 2, WIDTH), "open");
  assert.equal(swipeOutcome(-SWIPE_REVEAL_PX, WIDTH), "open");
  assert.equal(swipeOutcome(-WIDTH * 0.6, WIDTH), "remove");
});

test("swipeOutcome never removes on a row with no measured width", () => {
  assert.equal(swipeOutcome(-SWIPE_REVEAL_PX, 0), "open");
});
