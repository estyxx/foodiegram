// @ts-check

import { el } from "../lib/dom.js";
import { ROUND_LABELS } from "../lib/exercisePrograms.js";
import { exerciseCount, roundSteps } from "../lib/exerciseRounds.js";
import { Button } from "./Button.js";
import { PageHeader } from "./PageHeader.js";

/** @typedef {import("../api/client.js").RoutineCategory} RoutineCategory */
/** @typedef {import("../lib/exercisePrograms.js").ProgramPage} ProgramPage */
/** @typedef {import("../lib/exerciseRounds.js").RoundKind} RoundKind */

/**
 * @param {object} props
 * @param {string} props.label
 * @param {string} props.hint
 * @param {() => void} props.onClick
 * @param {boolean} [props.main] The one to reach for first.
 * @returns {HTMLButtonElement}
 */
function Choice({ label, hint, onClick, main = false }) {
  const button = el("button", main ? "round-choice round-choice--main" : "round-choice");
  button.type = "button";
  button.append(el("span", "round-choice__label", label), el("span", "round-choice__hint", hint));
  button.addEventListener("click", onClick);
  return button;
}

/**
 * How much was done today, and what still waits for a connection.
 * @param {number} doneToday
 * @param {number} waiting
 * @returns {string}
 */
function todayLine(doneToday, waiting) {
  const done = doneToday === 0 ? "Oggi: ancora niente" : `Oggi: ${exerciseCount(doneToday)}`;
  return waiting > 0 ? `${done} · ${waiting} da sincronizzare` : done;
}

/**
 * Start over from the easiest exercises, asked twice.
 * @param {() => void} onReset
 * @returns {HTMLElement}
 */
function ResetToday(onReset) {
  const box = el("div", "exercise-reset");
  box.setAttribute("aria-live", "polite");
  const ask = Button({
    label: "Riparti da capo (oggi)",
    kind: "quiet",
    onClick: () => {
      const no = Button({ label: "Annulla", onClick: () => box.replaceChildren(ask) });
      const yes = Button({
        label: "Riparti",
        kind: "danger",
        onClick: () => {
          onReset();
          box.replaceChildren(el("p", "", "Ripartito da capo ✓"));
        },
      });
      box.replaceChildren(
        el(
          "p",
          "",
          "Rotazione e livelli di oggi tornano al primo esercizio. Il registro degli esercizi fatti resta com'è.",
        ),
        yes,
        no,
      );
      no.focus();
    },
  });
  box.append(ask);
  return box;
}

/**
 * The start of an exercise page: which round to do.
 * @param {object} props
 * @param {ProgramPage} props.page
 * @param {RoutineCategory[]} props.routine
 * @param {number} props.doneToday
 * @param {number} props.waiting
 * @param {(kind: RoundKind) => void} props.onStart
 * @param {() => void} props.onProgress
 * @param {() => void} props.onReset
 * @returns {HTMLElement[]}
 */
export function ExerciseMenu({
  page,
  routine,
  doneToday,
  waiting,
  onStart,
  onProgress,
  onReset,
}) {
  /** @param {RoundKind} kind */
  const count = (kind) => roundSteps(kind, routine, {}).length;

  const choices = el("div", "round-choices");
  choices.append(
    Choice({
      label: ROUND_LABELS.short,
      hint: "1 esercizio per categoria · ~2 min",
      onClick: () => onStart("short"),
      main: true,
    }),
    Choice({
      label: ROUND_LABELS.surprise,
      hint: "1 a caso per categoria · Strengthen e Activate al tuo livello",
      onClick: () => onStart("surprise"),
    }),
    Choice({
      label: ROUND_LABELS.full,
      hint: `Tutti i ${count("full")} esercizi in sequenza`,
      onClick: () => onStart("full"),
    }),
  );
  if (page.positions.length > 0) {
    const pair = el("div", "round-choices__pair");
    pair.append(
      ...page.positions.map((kind) =>
        Choice({
          label: ROUND_LABELS[kind],
          hint: exerciseCount(count(kind)),
          onClick: () => onStart(kind),
        }),
      ),
    );
    choices.append(pair);
  }
  choices.append(
    Choice({
      label: "Progressi",
      hint: "Cosa hai fatto oggi e questa settimana",
      onClick: onProgress,
    }),
  );

  /** @type {HTMLElement[]} */
  const parts = [PageHeader({ title: page.title, intro: page.lede })];
  if (page.warning !== null) {
    const warning = el("p", "exercise-warning", page.warning);
    warning.setAttribute("role", "note");
    parts.push(warning);
  }
  const other = el("a", "exercise-other", `${page.other.label} ›`);
  other.href = page.other.href;
  parts.push(
    el("p", "exercise-today", todayLine(doneToday, waiting)),
    choices,
    ResetToday(onReset),
    other,
  );
  return parts;
}
