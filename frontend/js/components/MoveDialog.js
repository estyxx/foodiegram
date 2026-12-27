// @ts-check

import { displayTitle, formatWeekRange } from "../lib/format.js";
import { MEAL_SLOTS, addDays } from "../lib/week.js";
import { Dialog } from "./Dialog.js";
import { SLOT_LABEL } from "./WeekBoard.js";
import { WeekStepper } from "./WeekStepper.js";

/** @typedef {import("../lib/week.js").MealSlot} MealSlot */
/** @typedef {import("./DishCard.js").Dish} Dish */
/** @typedef {import("./WeekBoard.js").PlanDay} PlanDay */

const WEEK_STEP_DAYS = 7;

/**
 * @typedef {object} MoveRequest
 * @property {Dish} dish
 * @property {string} weekStart The week to show first (the dish's own).
 * @property {(weekStart: string) => Promise<PlanDay[]>} loadWeek All seven
 *   days of a week, with the dishes already planned there.
 * @property {(day: PlanDay, meal: MealSlot) => void} onMove
 * @property {() => void} onClose Fires when it closes without a move.
 */

/**
 * @typedef {object} MoveDialogView
 * @property {HTMLDialogElement} element
 * @property {(request: MoveRequest) => void} open
 */

/**
 * "Move to…": every lunch and dinner of a week as a button, with a week
 * stepper to reach earlier and later weeks. The menu path for what drag and
 * drop does on the desktop board (PLAN §15.6), and the only way to move a
 * dish on a phone.
 * @returns {MoveDialogView}
 */
export function MoveDialog() {
  /** @type {() => void} */
  let onClose = () => {};
  // The close event lands after a pick has already moved the dish (and
  // placed focus), so a pick must not also run onClose.
  let picked = false;
  const dialog = Dialog({
    name: "move-dialog",
    onClose: () => {
      if (!picked) {
        onClose();
      }
    },
  });

  return {
    element: dialog.element,
    open(request) {
      onClose = request.onClose;
      picked = false;
      const { dish } = request;
      let shownWeek = request.weekStart;
      // A slow week fetch must not overwrite a newer one.
      let latest = 0;

      dialog.setHead({ title: displayTitle(dish.display), kicker: "Move to…" });

      const stepper = WeekStepper({
        onPrevious: () => void showWeek(-WEEK_STEP_DAYS),
        onNext: () => void showWeek(WEEK_STEP_DAYS),
      });
      stepper.element.classList.add("move-dialog__weeks");

      const list = document.createElement("div");
      list.className = "move-dialog__days";

      /**
       * @param {number} deltaDays
       */
      async function showWeek(deltaDays) {
        shownWeek = addDays(shownWeek, deltaDays);
        const ticket = (latest += 1);
        stepper.setRange(formatWeekRange(shownWeek, addDays(shownWeek, 6)));
        list.replaceChildren(note("Loading…"));
        try {
          const days = await request.loadWeek(shownWeek);
          if (ticket === latest) {
            renderDays(days);
          }
        } catch {
          if (ticket === latest) {
            list.replaceChildren(note("Couldn't load that week — try again."));
          }
        }
      }

      /**
       * @param {PlanDay[]} days
       */
      function renderDays(days) {
        list.replaceChildren(
          ...days.map((day) => {
            const row = document.createElement("div");
            row.className = "move-dialog__day";
            row.setAttribute("role", "group");
            row.setAttribute("aria-label", day.full);
            const name = document.createElement("span");
            name.className = "move-dialog__name";
            const weekday = document.createElement("b");
            weekday.textContent = day.weekday;
            name.append(weekday, ` ${day.dayMonth}`);
            row.append(
              name,
              ...MEAL_SLOTS.map((meal) =>
                slotButton(dish, day, meal, () => {
                  picked = true;
                  dialog.close();
                  request.onMove(day, meal);
                }),
              ),
            );
            return row;
          }),
        );
      }

      dialog.body.replaceChildren(stepper.element, list);
      dialog.open();
      void showWeek(0).then(() => {
        const first = list.querySelector("button:not(:disabled)");
        if (first instanceof HTMLElement && dialog.element.open) {
          first.focus();
        }
      });
    },
  };
}

/**
 * One target slot. The dish's own slot, and any slot already holding the
 * same recipe (one row per recipe, D34), are shown but disabled.
 * @param {Dish} dish
 * @param {PlanDay} day
 * @param {MealSlot} meal
 * @param {() => void} onPick
 * @returns {HTMLButtonElement}
 */
function slotButton(dish, day, meal, onPick) {
  const from = dish.plannedMeal;
  const here = from.day === day.iso && from.meal === meal;
  const taken =
    !here && day.dishes[meal].some((d) => d.plannedMeal.recipe_code === from.recipe_code);

  const button = document.createElement("button");
  button.type = "button";
  button.className = "move-dialog__slot";
  button.disabled = here || taken;
  const note = here ? " · here" : taken ? " · already there" : "";
  button.textContent = `${SLOT_LABEL[meal]}${note}`;
  button.setAttribute(
    "aria-label",
    `${SLOT_LABEL[meal]}, ${day.full}${here ? ", where it is now" : taken ? ", already planned there" : ""}`,
  );
  const count = day.dishes[meal].length;
  if (!here && !taken && count > 0) {
    button.title = `${count} ${count === 1 ? "dish" : "dishes"} there already`;
  }
  button.addEventListener("click", onPick);
  return button;
}

/**
 * @param {string} text
 * @returns {HTMLElement}
 */
function note(text) {
  const row = document.createElement("p");
  row.className = "move-dialog__note";
  row.textContent = text;
  return row;
}
