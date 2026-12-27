// @ts-check

/** @typedef {import("../api/client.js").ExerciseProgram} ExerciseProgram */
/** @typedef {import("../api/client.js").LoggedExercise} LoggedExercise */
/** @typedef {import("../api/client.js").RoutineCategory} RoutineCategory */
/** @typedef {import("../api/client.js").RoutineExercise} RoutineExercise */

/** @typedef {"short" | "surprise" | "full" | "standing" | "lying"} RoundKind */

/** @typedef {Record<string, number>} Picks category name to exercise position */

/**
 * An exercise with what its category adds to it.
 * @typedef {RoutineExercise & {
 *   category: string,
 *   color: string,
 *   tint: string,
 *   note: string | null,
 * }} Step
 */

/** These move only when the person says "più difficile", never by themselves. */
const MANUAL_CATEGORIES = new Set(["Strengthen", "Activate"]);

/**
 * Exercises by body position, by name, for the back page only. Those done on all
 * fours, seated or in a plank fit neither.
 * @type {Record<"standing" | "lying", Set<string>>}
 */
const POSITIONS = {
  standing: new Set([
    "Hip Extension",
    "Forward Bend",
    "Marching",
    "Hip Up and Out",
    "Shoulder Blade Squeeze",
    "Standing Bow and Arrow",
    "Split Stance Hip Hinge",
    "Forward Bend Hip Hinge",
    "Squat",
    "Jefferson Curl",
    "Exercise Top End",
    "Lunge and Twist",
  ]),
  lying: new Set([
    "Pelvic Lift",
    "Knee Rolling",
    "Hip Flex",
    "Knees to Chest",
    "Front Lying Back Lift",
    "Leg Cross Overs",
    "Static Glutes",
    "Bilateral Bridge",
    "Offset Bridge",
    "Superman",
    "Deadbug",
  ]),
};

/**
 * Whether the person sets this category's level by hand.
 * @param {string} category
 * @returns {boolean}
 */
export function isManual(category) {
  return MANUAL_CATEGORIES.has(category);
}

/**
 * @param {RoutineCategory} category
 * @param {RoutineExercise} exercise
 * @returns {Step}
 */
function toStep({ name, color, tint, note }, exercise) {
  return { ...exercise, category: name, color, tint, note };
}

/**
 * The exercises of a round, in order. Short and surprise rounds take one from
 * each category, at the position in picks.
 * @param {RoundKind} kind
 * @param {RoutineCategory[]} routine
 * @param {Picks} picks
 * @returns {Step[]}
 */
export function roundSteps(kind, routine, picks) {
  if (kind === "short" || kind === "surprise") {
    return routine.map((category) => {
      const position = (picks[category.name] ?? 0) % category.exercises.length;
      return toStep(category, category.exercises[position]);
    });
  }
  const all = routine.flatMap((category) =>
    category.exercises.map((exercise) => toStep(category, exercise)),
  );
  return kind === "full" ? all : all.filter((step) => POSITIONS[kind].has(step.name));
}

/**
 * One at random from each category, except the ones set by hand: a surprise must
 * not jump to a harder exercise than the level chosen.
 * @param {RoutineCategory[]} routine
 * @param {Picks} rotation
 * @param {() => number} random 0 up to 1
 * @returns {Picks}
 */
export function drawSurprise(routine, rotation, random) {
  return Object.fromEntries(
    routine.map(({ name, exercises }) => [
      name,
      isManual(name) ? (rotation[name] ?? 0) : Math.floor(random() * exercises.length),
    ]),
  );
}

/**
 * Where the next short round starts: one exercise further in each category that
 * moves by itself.
 * @param {RoutineCategory[]} routine
 * @param {Picks} rotation
 * @returns {Picks}
 */
export function nextRotation(routine, rotation) {
  return Object.fromEntries(
    routine.map(({ name, exercises }) => {
      const position = rotation[name] ?? 0;
      return [name, isManual(name) ? position : (position + 1) % exercises.length];
    }),
  );
}

/**
 * One category made easier (-1) or harder (+1), within its exercises.
 * @param {RoutineCategory[]} routine
 * @param {Picks} picks
 * @param {string} name
 * @param {-1 | 1} step
 * @returns {Picks}
 */
export function withDifficulty(routine, picks, name, step) {
  const hardest = (routine.find((category) => category.name === name)?.exercises.length ?? 1) - 1;
  const position = Math.min(hardest, Math.max(0, (picks[name] ?? 0) + step));
  return { ...picks, [name]: position };
}

/**
 * Entries folded by exercise, in the order first done.
 * @param {LoggedExercise[]} entries
 * @returns {{ name: string, category: string, times: string[] }[]} times are ISO moments
 */
export function groupByExercise(entries) {
  /** @type {Map<string, { name: string, category: string, times: string[] }>} */
  const groups = new Map();
  for (const entry of entries) {
    const group = groups.get(entry.exercise);
    if (group) {
      group.times.push(entry.completed_at);
    } else {
      groups.set(entry.exercise, {
        name: entry.exercise,
        category: entry.category,
        times: [entry.completed_at],
      });
    }
  }
  return [...groups.values()];
}

/**
 * What the server confirmed plus what still waits to be sent, each tap once.
 * @param {LoggedExercise[]} confirmed
 * @param {LoggedExercise[]} pending
 * @param {{ start: string, end: string }} days ISO dates, both included
 * @returns {LoggedExercise[]}
 */
export function mergedEntries(confirmed, pending, { start, end }) {
  const known = new Set(confirmed.map((entry) => entry.client_id));
  return [...confirmed, ...pending.filter((entry) => !known.has(entry.client_id))].filter(
    ({ done_on: day }) => day >= start && day <= end,
  );
}

/**
 * @param {number} count
 * @returns {string}
 */
export function exerciseCount(count) {
  return `${count} ${count === 1 ? "esercizio" : "esercizi"}`;
}
