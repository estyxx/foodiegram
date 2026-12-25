// @ts-check

import { el } from "../lib/dom.js";
import { Button } from "./Button.js";

/** @typedef {import("../api/client.js").ExerciseCard} CardData */

/**
 * One exercise, with the three answers to it.
 * @param {object} props
 * @param {CardData} props.card
 * @param {() => Promise<void>} props.onDone
 * @param {() => Promise<void>} props.onAnother
 * @param {() => void} props.onNotNow
 * @returns {HTMLElement}
 */
export function ExerciseCard({ card, onDone, onAnother, onNotNow }) {
  const article = el("article", "exercise-card");
  if (card.image_url !== null) {
    const image = el("img", "exercise-card__image");
    image.src = card.image_url;
    image.alt = "";
    image.addEventListener("error", () => image.remove());
    article.append(image);
  }
  const name = el("h2", "exercise-card__name", card.exercise);
  name.tabIndex = -1;
  const reps = el("p", "exercise-card__reps", card.reps);
  const tip = el("p", "exercise-card__tip", card.tip);
  // The routines are written in Italian; the app around them is in English.
  reps.lang = "it";
  tip.lang = "it";

  const done = Button({ label: "Done", kind: "primary", onClick: onDone });
  done.classList.add("exercise-card__done");
  const others = el("div", "exercise-card__others");
  others.append(
    Button({ label: "Another one", onClick: onAnother }),
    Button({ label: "Not now", kind: "quiet", onClick: onNotNow }),
  );
  article.append(name, reps, tip, done, others);
  return article;
}
