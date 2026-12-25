import assert from "node:assert/strict";
import { test } from "node:test";

import { completion, weekDots, weekLine, withToday } from "../js/lib/exerciseCard.js";

test("the week is seven dots from Monday, marking today and the days moved", () => {
  const dots = weekDots(["2026-12-22"], "2026-12-25");

  assert.equal(dots.length, 7);
  assert.equal(dots[0].day, "2026-12-21");
  assert.deepEqual(
    dots.filter((dot) => dot.moved).map((dot) => dot.day),
    ["2026-12-22"],
  );
  assert.deepEqual(
    dots.filter((dot) => dot.today).map((dot) => dot.day),
    ["2026-12-25"],
  );
});

test("a second exercise the same day does not add a day", () => {
  const once = withToday([], "2026-12-25");

  assert.deepEqual(withToday(once, "2026-12-25"), ["2026-12-25"]);
  assert.equal(weekLine(once.length), "You moved 1 day this week.");
});

test("a done card is logged under its own program and local day", () => {
  const body = completion(
    {
      key: "wrist:fist",
      program: "wrist",
      category: "Mobilize",
      exercise_id: "fist",
      exercise: "Fist",
      reps: "10",
      tip: "",
      image_url: null,
      active_days: [],
    },
    { clientId: "id", today: "2026-12-25", now: new Date("2026-12-25T23:30:00Z") },
  );

  assert.equal(body.program, "wrist");
  assert.equal(body.done_on, "2026-12-25");
  assert.equal(body.completed_at, "2026-12-25T23:30:00.000Z");
});
