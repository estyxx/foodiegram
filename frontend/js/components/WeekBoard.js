// @ts-check

import { DishCard } from "./DishCard.js";
import { DayCalories } from "./DayCalories.js";
import { FoodList } from "./FoodList.js";
import { el } from "../lib/dom.js";
import { DAY_MEALS, isMealSlot } from "../lib/week.js";

/** @typedef {import("../lib/week.js").MealSlot} MealSlot */
/** @typedef {import("./DishCard.js").Dish} Dish */
/** @typedef {import("./DishCard.js").DishHandlers} DishHandlers */

/** @type {Record<MealSlot, string>} */
export const SLOT_LABEL = { lunch: "Lunch", dinner: "Dinner" };

/** @typedef {typeof DAY_MEALS[number]} DayMeal */

/** @type {Record<DayMeal, string>} */
export const MEAL_LABEL = { ...SLOT_LABEL, breakfast: "Breakfast", snack: "Snacks" };

/**
 * One day of the shown week, ready to draw.
 * @typedef {object} PlanDay
 * @property {string} iso ISO date.
 * @property {string} weekday "MAR".
 * @property {string} dayMonth "27 ott".
 * @property {string} full "Martedì 27 ottobre".
 * @property {number} dayNumber 27.
 * @property {boolean} isToday
 * @property {Record<MealSlot, Dish[]>} dishes
 * @property {import("../api/client.js").FoodDay | null} food Null when the day
 *   has no calories to show.
 */

/**
 * @typedef {DishHandlers & {
 *   onAdd: (day: PlanDay, meal: MealSlot) => void,
 *   onDrop: (dish: Dish, day: PlanDay, meal: MealSlot) => void,
 * }} BoardHandlers
 */

/** The drag payload type; other drags (files, links) never light a cell up. */
export const DRAG_TYPE = "application/x-dispensa-dish";
// How long after the last dragover a mousemove counts as "the drag ended".
const DRAG_SETTLE_MS = 300;

/**
 * @typedef {object} WeekBoardView
 * @property {HTMLElement} element
 * @property {(days: PlanDay[], openMenu: string | null) => void} render
 */

/**
 * Desktop: meals as rows and days as columns, so Tuesday's lunch sits beside
 * Wednesday's.
 * @param {BoardHandlers} handlers
 * @returns {WeekBoardView}
 */
export function WeekBoard(handlers) {
  const board = document.createElement("div");
  board.className = "week-board";

  /**
   * The dish being dragged. dragover cannot read the payload, only its type,
   * so the board keeps the dish itself to tell which cells may take it.
   * @type {Dish | null}
   */
  let dragging = null;

  /** @type {DragHooks} */
  const drag = {
    start(dish, card, event) {
      dragging = dish;
      event.dataTransfer?.setData(DRAG_TYPE, dish.key);
      event.dataTransfer?.setData("text/plain", dish.display.title ?? dish.display.code);
      if (event.dataTransfer) {
        event.dataTransfer.effectAllowed = "move";
      }
      board.classList.add("week-board--dragging");
      card.classList.add("dish-card--dragging");
      // Turning the week mid-drag re-renders the board and removes the
      // dragged card, which then never gets dragend. Mouse events stop while
      // a drag runs and dragover keeps firing, so a mousemove with no recent
      // dragover means the drag is over: tidy up then.
      let lastOver = Date.now();
      const seen = () => {
        lastOver = Date.now();
      };
      const settle = () => {
        if (Date.now() - lastOver < DRAG_SETTLE_MS) {
          return;
        }
        document.removeEventListener("dragover", seen);
        document.removeEventListener("mousemove", settle);
        if (dragging === dish) {
          drag.end(card);
        }
      };
      document.addEventListener("dragover", seen);
      document.addEventListener("mousemove", settle);
    },
    end(card) {
      dragging = null;
      board.classList.remove("week-board--dragging");
      card.classList.remove("dish-card--dragging");
      for (const cell of board.querySelectorAll(".week-board__cell--drop")) {
        cell.classList.remove("week-board__cell--drop");
      }
    },
    accepts(day, meal) {
      if (dragging === null) {
        return false;
      }
      const from = dragging.plannedMeal;
      if (from.day === day.iso && from.meal === meal) {
        return false;
      }
      // A slot keeps one row per recipe (D34), so it cannot take a second copy.
      return !day.dishes[meal].some((d) => d.plannedMeal.recipe_code === from.recipe_code);
    },
    drop(day, meal) {
      const dish = dragging;
      const ok = dish !== null && drag.accepts(day, meal);
      // The move re-renders the board and the dragged card with it, and a
      // removed source gets no dragend, so tidy up here first.
      dragging = null;
      board.classList.remove("week-board--dragging");
      if (ok) {
        handlers.onDrop(dish, day, meal);
      }
    },
  };

  return {
    element: board,
    render(days, openMenu) {
      board.style.setProperty("--days", String(days.length));
      const corner = document.createElement("div");
      /** @type {HTMLElement[]} */
      const cells = [corner, ...days.map(dayHeader)];
      if (days.some((day) => day.food !== null)) {
        cells.push(
          el("div", "week-board__slot week-board__slot--kcal", "Kcal"),
          ...days.map((day) =>
            day.food === null ? el("div", "") : DayCalories(day.food, { compact: true }),
          ),
        );
      }
      for (const meal of DAY_MEALS) {
        if (isMealSlot(meal)) {
          cells.push(
            el("div", "week-board__slot", MEAL_LABEL[meal]),
            ...days.map((day) => buildCell(day, meal, openMenu, handlers, drag)),
          );
        } else if (days.some((day) => extrasAt(day, meal).length > 0)) {
          cells.push(
            el("div", "week-board__slot", MEAL_LABEL[meal]),
            ...days.map((day) => logCell(extrasAt(day, meal))),
          );
        }
      }
      board.replaceChildren(...cells);
    },
  };
}

/**
 * The food eaten at a meal that was not on the plan.
 * @param {PlanDay} day
 * @param {DayMeal} meal
 * @returns {import("../api/client.js").FoodEntry[]}
 */
export function extrasAt(day, meal) {
  return day.food?.extras.filter((entry) => entry.meal === meal) ?? [];
}

/**
 * @param {import("../api/client.js").FoodEntry[]} extras
 * @returns {HTMLElement}
 */
function logCell(extras) {
  const cell = el("div", "week-board__cell week-board__cell--log");
  if (extras.length > 0) {
    cell.append(FoodList(extras));
  }
  return cell;
}

/**
 * @param {PlanDay} day
 * @returns {HTMLElement}
 */
function dayHeader(day) {
  const head = document.createElement("div");
  head.className = "week-board__day";
  head.classList.toggle("week-board__day--today", day.isToday);
  const name = document.createElement("b");
  name.textContent = day.weekday;
  const date = document.createElement("span");
  date.textContent = day.dayMonth;
  head.append(name, date);
  if (day.isToday) {
    head.append(todayPill());
  }
  return head;
}

/**
 * @returns {HTMLElement}
 */
export function todayPill() {
  const pill = document.createElement("span");
  pill.className = "today-pill";
  pill.textContent = "today";
  return pill;
}

/**
 * @typedef {object} DragHooks
 * @property {(dish: Dish, card: HTMLElement, event: DragEvent) => void} start
 * @property {(card: HTMLElement) => void} end
 * @property {(day: PlanDay, meal: MealSlot) => boolean} accepts
 * @property {(day: PlanDay, meal: MealSlot) => void} drop
 */

/**
 * @param {PlanDay} day
 * @param {MealSlot} meal
 * @param {string | null} openMenu
 * @param {BoardHandlers} handlers
 * @param {DragHooks} drag
 * @returns {HTMLElement}
 */
function buildCell(day, meal, openMenu, handlers, drag) {
  const cell = document.createElement("div");
  cell.className = "week-board__cell";
  cell.classList.toggle("week-board__cell--today", day.isToday);

  const dishes = day.dishes[meal];
  for (const dish of dishes) {
    const card = DishCard(dish, openMenu === dish.key, handlers);
    // A dish added moments ago has no server id yet, so nothing to move.
    if (dish.plannedMeal.id !== null) {
      card.draggable = true;
      card.addEventListener("dragstart", (event) => drag.start(dish, card, event));
      card.addEventListener("dragend", () => drag.end(card));
    }
    cell.append(card);
  }

  const extras = extrasAt(day, meal);
  if (extras.length > 0) {
    cell.append(FoodList(extras));
  }

  cell.addEventListener("dragover", (event) => {
    if (!event.dataTransfer?.types.includes(DRAG_TYPE) || !drag.accepts(day, meal)) {
      return;
    }
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
    cell.classList.add("week-board__cell--drop");
  });
  cell.addEventListener("dragleave", (event) => {
    // Leaving for a child (a card inside the cell) is not leaving the cell.
    if (!(event.relatedTarget instanceof Node && cell.contains(event.relatedTarget))) {
      cell.classList.remove("week-board__cell--drop");
    }
  });
  cell.addEventListener("drop", (event) => {
    event.preventDefault();
    cell.classList.remove("week-board__cell--drop");
    drag.drop(day, meal);
  });

  const add = document.createElement("button");
  add.type = "button";
  add.className = "add-dish";
  add.classList.toggle("add-dish--more", dishes.length > 0);
  add.textContent = dishes.length > 0 ? "+ another" : "+ add";
  add.dataset.focusKey = `add-${day.iso}-${meal}`;
  add.setAttribute("aria-label", `Add a dish to ${day.weekday} ${day.dayMonth} ${SLOT_LABEL[meal]}`);
  add.addEventListener("click", () => handlers.onAdd(day, meal));
  cell.append(add);
  return cell;
}
