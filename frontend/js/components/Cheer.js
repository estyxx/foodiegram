// @ts-check

import { el } from "../lib/dom.js";

const CHEERS = ["Done!", "Nice one.", "Look at you.", "That counts.", "Easy win."];
const SPARKS = 14;

/**
 * The small reward after Done: a cheer and a burst of dots. The burst is drawn
 * by CSS only when the person has not asked for reduced motion.
 * @returns {HTMLElement}
 */
export function Cheer() {
  const box = el("div", "cheer");
  const burst = el("div", "cheer__burst");
  burst.setAttribute("aria-hidden", "true");
  for (let index = 0; index < SPARKS; index += 1) {
    const spark = el("span", "cheer__spark");
    spark.style.setProperty("--angle", `${(360 / SPARKS) * index}deg`);
    burst.append(spark);
  }
  const words = CHEERS[Math.floor(Math.random() * CHEERS.length)];
  const title = el("h2", "cheer__title", words);
  title.tabIndex = -1;
  box.append(burst, title);
  return box;
}
