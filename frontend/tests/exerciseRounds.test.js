import assert from "node:assert/strict";
import { test } from "node:test";

import {
  drawSurprise,
  groupByExercise,
  mergedEntries,
  nextRotation,
  roundSteps,
  withDifficulty,
} from "../js/lib/exerciseRounds.js";

const exercise = (name) => ({ id: name, name, pose: "", image_url: null, reps: "10", tip: "" });
const category = (name, exercises) => ({
  name,
  color: "#000",
  tint: "#fff",
  note: null,
  exercises: exercises.map(exercise),
});
const ROUTINE = [
  category("Mobilize", ["Pelvic Lift", "Cat Camel"]),
  category("Strengthen", ["Squat", "Plank", "Superman"]),
];
const names = (steps) => steps.map((step) => step.name);
const entry = (client_id, exerciseName, done_on) => ({
  client_id,
  exercise_id: exerciseName,
  exercise: exerciseName,
  program: "back",
  category: "Mobilize",
  done_on,
  completed_at: `${done_on}T10:00:00Z`,
});

test("a short round takes one exercise from each category, at its position", () => {
  assert.deepEqual(names(roundSteps("short", ROUTINE, {})), ["Pelvic Lift", "Squat"]);
  assert.deepEqual(names(roundSteps("short", ROUTINE, { Mobilize: 3, Strengthen: 1 })), [
    "Cat Camel",
    "Plank",
  ]);
});

test("a body position keeps only its own exercises", () => {
  assert.equal(roundSteps("full", ROUTINE, {}).length, 5);
  assert.deepEqual(names(roundSteps("standing", ROUTINE, {})), ["Squat"]);
  assert.deepEqual(names(roundSteps("lying", ROUTINE, {})), ["Pelvic Lift", "Superman"]);
});

test("nothing moves the hand-set level but the person", () => {
  const rotation = { Mobilize: 1, Strengthen: 1 };

  assert.deepEqual(nextRotation(ROUTINE, rotation), { Mobilize: 0, Strengthen: 1 });
  assert.deepEqual(drawSurprise(ROUTINE, rotation, () => 0), { Mobilize: 0, Strengthen: 1 });
});

test("the level stops at the easiest and the hardest", () => {
  assert.equal(withDifficulty(ROUTINE, {}, "Strengthen", -1).Strengthen, 0);
  assert.equal(withDifficulty(ROUTINE, { Strengthen: 2 }, "Strengthen", 1).Strengthen, 2);
});

test("a tap both sent and still waiting counts once, inside the days asked", () => {
  const sent = entry("a", "Squat", "2026-12-22");
  const waiting = [sent, entry("b", "Squat", "2026-12-23"), entry("c", "Squat", "2026-12-29")];
  const week = mergedEntries([sent], waiting, { start: "2026-12-21", end: "2026-12-27" });

  assert.deepEqual(
    week.map((row) => row.client_id),
    ["a", "b"],
  );
  assert.equal(groupByExercise(week)[0].times.length, 2);
});
