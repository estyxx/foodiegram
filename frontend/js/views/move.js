// @ts-check

import { getExerciseCard, getNudges, logExercise } from "../api/client.js";
import { Button } from "../components/Button.js";
import { Cheer } from "../components/Cheer.js";
import { ExerciseCard } from "../components/ExerciseCard.js";
import { NudgeSettings } from "../components/NudgeSettings.js";
import { PageHeader } from "../components/PageHeader.js";
import { WeekDots } from "../components/WeekDots.js";
import { el } from "../lib/dom.js";
import { completion, withToday } from "../lib/exerciseCard.js";
import { isoDate } from "../lib/week.js";

/** @typedef {import("../api/client.js").ExerciseCard} CardData */

/**
 * Render the surprise exercise page (#move, or #move/<key> from a nudge).
 * @param {HTMLElement} container
 * @param {string} [show] the exercise a nudge offered
 */
export async function renderMove(container, show) {
  const [first, nudges] = await Promise.all([
    getExerciseCard(isoDate(new Date()), { show }),
    getNudges(),
  ]);
  /** @type {string[]} Every card shown this visit, so "another" is always new. */
  const seen = [];
  let activeDays = first.active_days;

  const page = el("div", "move page--narrow");
  const stage = el("div", "move__stage");
  const error = el("p", "move__error");
  error.setAttribute("role", "alert");
  const week = el("div", "move__week");
  page.append(
    PageHeader({ title: "One tiny exercise" }),
    stage,
    error,
    week,
    NudgeSettings(nudges),
  );
  container.replaceChildren(page);
  showCard(first);

  function paintWeek() {
    week.replaceChildren(WeekDots({ activeDays, today: isoDate(new Date()) }));
  }

  async function drawAnother() {
    try {
      const card = await getExerciseCard(isoDate(new Date()), { skip: seen });
      showCard(card);
      stage.querySelector("h2")?.focus();
    } catch {
      error.textContent = "Couldn't get another one. Check the connection.";
    }
  }

  /** @param {CardData} card */
  function showCard(card) {
    seen.push(card.key);
    activeDays = card.active_days;
    error.textContent = "";
    const clientId = crypto.randomUUID();
    stage.replaceChildren(
      ExerciseCard({
        card,
        onDone: async () => {
          const now = new Date();
          const today = isoDate(now);
          try {
            await logExercise(completion(card, { clientId, today, now }));
          } catch {
            error.textContent = "Couldn't save that. Check the connection and tap Done again.";
            return;
          }
          error.textContent = "";
          activeDays = withToday(activeDays, today);
          paintWeek();
          showEnd(Cheer(), "One more");
        },
        onAnother: drawAnother,
        onNotNow: () => {
          error.textContent = "";
          const rest = el("h2", "move__rest", "No problem. Later, then.");
          rest.tabIndex = -1;
          showEnd(rest, "Show me one");
        },
      }),
    );
    paintWeek();
  }

  /**
   * Swap the card for its ending, with a way to go on.
   * @param {HTMLElement} ending
   * @param {string} again
   */
  function showEnd(ending, again) {
    const box = el("div", "move__end");
    box.append(ending, Button({ label: again, onClick: drawAnother }));
    stage.replaceChildren(box);
    stage.querySelector("h2")?.focus();
  }
}
