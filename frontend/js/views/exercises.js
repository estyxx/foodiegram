// @ts-check

import { Button } from "../components/Button.js";
import { ExerciseMenu } from "../components/ExerciseMenu.js";
import { TodayProgress, WeekProgress } from "../components/ExerciseProgress.js";
import { ExerciseStep, RoundEnd, RoundProgress } from "../components/ExerciseRound.js";
import { PageHeader } from "../components/PageHeader.js";
import { StateMessage } from "../components/StateMessage.js";
import { el } from "../lib/dom.js";
import { completion } from "../lib/exerciseCard.js";
import { exerciseLog, loadRotation, loadRoutine, saveRotation } from "../lib/exerciseLog.js";
import { PROGRAM_PAGES, ROUND_LABELS } from "../lib/exercisePrograms.js";
import {
  drawSurprise,
  nextRotation,
  roundSteps,
  withDifficulty,
} from "../lib/exerciseRounds.js";
import { addDays, isoDate, weekStartOf } from "../lib/week.js";

/** @typedef {import("../api/client.js").ExerciseProgram} ExerciseProgram */
/** @typedef {import("../lib/exerciseRounds.js").Picks} Picks */
/** @typedef {import("../lib/exerciseRounds.js").RoundKind} RoundKind */

/**
 * @typedef {object} Round
 * @property {RoundKind} kind
 * @property {Picks} picks which exercise of each category, for a round of one each
 * @property {number} position
 * @property {Set<number>} done
 */

/**
 * Render an exercise page (#back or #wrist): the menu, a round in progress, or
 * the progress screen. The page speaks Italian, like the routines.
 * @param {HTMLElement} container
 * @param {ExerciseProgram} program
 */
export async function renderExercises(container, program) {
  const page = PROGRAM_PAGES[program];
  const routine = await loadRoutine(program);
  const log = exerciseLog(program);

  let today = isoDate(new Date());
  let rotation = loadRotation(program, today);
  /** @type {Round | null} */
  let round = null;
  /** @type {number | null} How far back the progress screen looks; null when closed. */
  let weeksBack = null;
  /** @type {"ready" | "loading" | "failed"} */
  let weekStatus = "ready";

  const root = el("div", "exercises page--narrow");
  root.lang = "it";
  container.replaceChildren(root);

  /** A new day starts again from the easiest exercises. */
  function syncDay() {
    const day = isoDate(new Date());
    if (day !== today) {
      today = day;
      rotation = {};
      weeksBack = weeksBack === null ? null : 0;
      void refreshToday();
    }
  }

  function todayEntries() {
    return log.week(today).filter((entry) => entry.done_on === today);
  }

  async function refreshToday() {
    await log.refresh(today);
    repaint();
  }

  /** @param {Picks} next */
  function setRotation(next) {
    rotation = next;
    saveRotation(program, today, rotation);
  }

  // ---- the round ------------------------------------------------------------

  /** @param {RoundKind} kind */
  function start(kind) {
    syncDay();
    const picks = kind === "surprise" ? drawSurprise(routine, rotation, Math.random) : rotation;
    round = { kind, picks, position: 0, done: new Set() };
    show();
  }

  function backToMenu() {
    // Leaving halfway must not skip an exercise at the next round.
    if (round?.kind === "short" && round.position >= roundSteps("short", routine, {}).length) {
      setRotation(nextRotation(routine, rotation));
    }
    round = null;
    weeksBack = null;
    show();
  }

  /**
   * @param {Round} current
   * @returns {HTMLElement[]}
   */
  function roundScreen(current) {
    const { kind, picks, position, done } = current;
    const steps = roundSteps(kind, routine, picks);
    const step = steps[position];
    const header = PageHeader({ title: ROUND_LABELS[kind], actions: [menuButton()] });
    const progress = RoundProgress(steps.length, position, done);
    if (!step) {
      return [
        header,
        progress,
        RoundEnd({ kind, done: done.size, total: steps.length, onMenu: backToMenu }),
      ];
    }
    const goOn = () => {
      current.position += 1;
      show();
    };
    return [
      header,
      progress,
      ExerciseStep({
        step,
        kind,
        timesToday: todayEntries().filter((entry) => entry.exercise === step.name).length,
        onDone: () => {
          const now = new Date();
          log.add(
            completion(
              { exercise_id: step.id, exercise: step.name, program, category: step.category },
              { clientId: crypto.randomUUID(), today: isoDate(now), now },
            ),
          );
          void log.flush().then(repaint);
          done.add(position);
          goOn();
        },
        onSkip: goOn,
        onDifficulty: (delta) => {
          setRotation(withDifficulty(routine, rotation, step.category, delta));
          current.picks = { ...picks, [step.category]: rotation[step.category] };
          show();
        },
      }),
      el("p", "exercise-counter", `${position + 1} di ${steps.length}`),
    ];
  }

  // ---- progress ---------------------------------------------------------------

  /** @param {number} next weeks back from this one */
  function showWeek(next) {
    syncDay();
    weeksBack = Math.max(0, next);
    weekStatus = "loading";
    repaint();
    void refreshWeek();
  }

  async function refreshWeek() {
    if (weeksBack === null) {
      return;
    }
    const asked = weeksBack;
    const read = await log.refresh(addDays(today, -7 * asked));
    if (weeksBack === asked) {
      weekStatus = read ? "ready" : "failed";
      repaint();
    }
  }

  /**
   * @param {number} back
   * @returns {HTMLElement[]}
   */
  function progressScreen(back) {
    const day = addDays(today, -7 * back);
    const parts = [PageHeader({ title: "Progressi", actions: [menuButton()] })];
    if (back === 0) {
      parts.push(TodayProgress({ entries: todayEntries(), today, routine }));
    }
    parts.push(
      WeekProgress({
        entries: log.week(day),
        weekStart: weekStartOf(day),
        today,
        weeksBack: back,
        status: weekStatus,
        known: log.isLoaded(day),
        routine,
        onWeek: showWeek,
      }),
    );
    if (log.waiting() > 0) {
      parts.push(
        StateMessage(`${log.waiting()} da sincronizzare: partono appena torni online.`, "note"),
      );
    }
    return parts;
  }

  // ---- painting ---------------------------------------------------------------

  function menuButton() {
    return Button({ label: "‹ Menu", onClick: backToMenu });
  }

  function screen() {
    if (round !== null) {
      return roundScreen(round);
    }
    if (weeksBack !== null) {
      return progressScreen(weeksBack);
    }
    return ExerciseMenu({
      page,
      routine,
      doneToday: todayEntries().length,
      waiting: log.waiting(),
      onStart: start,
      onProgress: () => {
        showWeek(0);
        show();
      },
      onReset: () => setRotation({}),
    });
  }

  /** Move to another screen: from the top, and read from its title. */
  function show() {
    root.replaceChildren(...screen());
    window.scrollTo(0, 0);
    const title = root.querySelector(round === null ? "h1" : "h2");
    if (title instanceof HTMLElement) {
      title.tabIndex = -1;
      title.focus({ preventScroll: true });
    }
  }

  /** Bring the same screen up to date, keeping the keyboard where it was. */
  function repaint() {
    if (!root.isConnected) {
      return;
    }
    const controls = () => /** @type {HTMLElement[]} */ ([...root.querySelectorAll("button, a, [tabindex]")]);
    const focused = controls().findIndex((control) => control === document.activeElement);
    root.replaceChildren(...screen());
    controls()[focused]?.focus({ preventScroll: true });
  }

  // A phone keeps the app alive in the background: on return, check the day, read
  // today's log again and send anything still waiting.
  const onVisible = () => {
    if (!root.isConnected) {
      document.removeEventListener("visibilitychange", onVisible);
      return;
    }
    if (document.visibilityState !== "visible") {
      return;
    }
    if (round === null) {
      syncDay();
    }
    void refreshToday();
    void refreshWeek();
    void log.flush().then(repaint);
  };
  document.addEventListener("visibilitychange", onVisible);

  root.replaceChildren(...screen());
  void refreshToday();
  void log.flush().then(repaint);
}
