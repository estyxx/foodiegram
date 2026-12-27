// @ts-check

import { el } from "../lib/dom.js";
import { isManual } from "../lib/exerciseRounds.js";
import { Button } from "./Button.js";
import { Dot } from "./Dot.js";
import { PoseFigure } from "./PoseFigure.js";

/** @typedef {import("../lib/exerciseRounds.js").RoundKind} RoundKind */
/** @typedef {import("../lib/exerciseRounds.js").Step} Step */

/** What changes at the next round, said once a round is over. */
const NEXT_TIME = /** @type {Partial<Record<RoundKind, string>>} */ ({
  short:
    "Al prossimo giro breve, Mobilize e Move passano agli esercizi successivi in rotazione. " +
    "Strengthen e Activate restano al livello attuale. Domani si riparte da capo.",
  surprise:
    "Il giro a sorpresa non sposta la rotazione: il prossimo giro breve riparte da dove eri.",
});

/**
 * One bar per exercise: done, now, or still to come.
 * @param {number} total
 * @param {number} position
 * @param {Set<number>} done
 * @returns {HTMLElement}
 */
export function RoundProgress(total, position, done) {
  const bar = el("div", "round-progress");
  bar.setAttribute("role", "progressbar");
  bar.setAttribute("aria-label", "Avanzamento");
  bar.setAttribute("aria-valuemin", "0");
  bar.setAttribute("aria-valuemax", String(total));
  bar.setAttribute("aria-valuenow", String(position));
  for (let index = 0; index < total; index += 1) {
    const mark = el("span", "round-progress__mark");
    mark.classList.toggle("round-progress__mark--done", done.has(index));
    mark.classList.toggle("round-progress__mark--now", index === position);
    bar.append(mark);
  }
  return bar;
}

/**
 * The exercise's photo, else its stick figure, else nothing. A photo that fails
 * to load is removed: no picture beats a broken one.
 * @param {Step} step
 * @returns {Element | null}
 */
function picture(step) {
  if (step.image_url === null) {
    return PoseFigure(step.pose);
  }
  const image = el("img", "exercise-card__image exercise-card__image--whole");
  image.src = step.image_url;
  image.alt = "";
  image.addEventListener("error", () => image.remove());
  return image;
}

/**
 * One exercise of a round.
 * @param {object} props
 * @param {Step} props.step
 * @param {RoundKind} props.kind
 * @param {number} props.timesToday
 * @param {() => void} props.onDone
 * @param {() => void} props.onSkip
 * @param {(step: -1 | 1) => void} props.onDifficulty
 * @returns {HTMLElement}
 */
export function ExerciseStep({ step, kind, timesToday, onDone, onSkip, onDifficulty }) {
  const article = el("article", "exercise-card");
  article.style.backgroundColor = step.tint;

  const category = el("p", "exercise-card__category");
  category.style.setProperty("--dot", step.color);
  category.append(Dot(), step.category);
  article.append(category);
  if (step.note !== null) {
    article.append(el("p", "exercise-card__note", step.note));
  }
  const image = picture(step);
  if (image) {
    article.append(image);
  }
  article.append(
    el("h2", "exercise-card__name", step.name),
    el("p", "exercise-card__reps", step.reps),
  );
  if (timesToday > 0) {
    const times = `Fatto ${timesToday} ${timesToday === 1 ? "volta" : "volte"} oggi`;
    article.append(el("p", "exercise-card__times", times));
  }
  article.append(el("p", "exercise-card__tip", step.tip));

  if ((kind === "short" || kind === "surprise") && isManual(step.category)) {
    const levels = el("div", "exercise-card__levels");
    levels.append(
      Button({ label: "‹ Più facile", onClick: () => onDifficulty(-1) }),
      Button({ label: "Più difficile ›", onClick: () => onDifficulty(1) }),
    );
    article.append(levels);
  }
  const done = Button({ label: "Fatto", kind: "primary", onClick: onDone });
  done.classList.add("exercise-card__done");
  const others = el("div", "exercise-card__others");
  others.append(Button({ label: "Salta per oggi", kind: "quiet", onClick: onSkip }));
  article.append(done, others);
  return article;
}

/**
 * The end of a round.
 * @param {object} props
 * @param {RoundKind} props.kind
 * @param {number} props.done
 * @param {number} props.total
 * @param {() => void} props.onMenu
 * @returns {HTMLElement}
 */
export function RoundEnd({ kind, done, total, onMenu }) {
  const box = el("div", "move__end");
  box.append(
    el("h2", "cheer__title", "Fatto per oggi"),
    el("p", "", `${done} di ${total} esercizi completati`),
  );
  const next = NEXT_TIME[kind];
  if (next) {
    box.append(el("p", "exercise-card__note", next));
  }
  box.append(Button({ label: "Torna al menu", onClick: onMenu }));
  return box;
}
