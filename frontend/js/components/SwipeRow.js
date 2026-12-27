// @ts-check

import { el } from "../lib/dom.js";
import { SWIPE_REVEAL_PX, swipeAxis, swipeOffset, swipeOutcome } from "../lib/swipe.js";

/**
 * @typedef {object} SwipeRowView
 * @property {HTMLElement} element
 * @property {() => void} close Slide back into place.
 */

/**
 * A row that a touch can slide. Left part way shows a button, left all the way
 * runs it, right runs the other action. Mouse and keyboard need their own way to
 * both, since only a touch slides.
 * @param {object} props
 * @param {HTMLElement} props.front The row itself.
 * @param {{ label: string, name: string, onAction: () => void }} props.left The
 *   button behind it, with what a screen reader says.
 * @param {{ label: string, onAction: () => void }} props.right
 * @param {boolean} props.open Whether it starts slid open.
 * @param {(open: boolean) => void} props.onOpenChange
 * @param {() => void} props.onTouch A finger landed on it, so another open row
 *   can close.
 * @returns {SwipeRowView}
 */
export function SwipeRow({ front, left, right, open, onOpenChange, onTouch }) {
  const element = el("div", "swipe-row");
  front.classList.add("swipe-row__front");
  const button = el("button", "swipe-row__left", left.label);
  button.type = "button";
  button.setAttribute("aria-label", left.name);
  button.addEventListener("click", left.onAction);
  // Only a hint while the finger drags right.
  const hint = el("span", "swipe-row__right", right.label);
  hint.setAttribute("aria-hidden", "true");
  element.append(button, hint, front);

  let isOpen = open;
  /** @type {{ x: number, y: number, open: boolean, axis: "x" | "y" | null, offset: number } | null} */
  let gesture = null;
  // A finished swipe still ends in a click on the row; that click must not
  // reach it.
  let swallowClick = false;

  /**
   * Place the front layer, and expose the button only while it shows, so a
   * closed row has one tab stop and one thing to read.
   * @param {number} offset
   * @param {boolean} dragging
   */
  function place(offset, dragging) {
    element.classList.toggle("swipe-row--dragging", dragging);
    element.classList.toggle("swipe-row--right", offset > 0);
    front.style.transform = offset === 0 ? "" : `translateX(${offset}px)`;
    const shown = offset < 0;
    button.tabIndex = shown ? 0 : -1;
    button.toggleAttribute("aria-hidden", !shown);
  }

  /** @param {boolean} next */
  function settle(next) {
    if (next !== isOpen) {
      isOpen = next;
      onOpenChange(next);
    }
    place(next ? -SWIPE_REVEAL_PX : 0, false);
  }

  function finish() {
    if (gesture === null) {
      return;
    }
    const { axis, offset, open: startedOpen } = gesture;
    gesture = null;
    if (axis !== "x") {
      // A tap on an open row closes it. Browsers do not reliably send a click
      // for a tap on a slid row, so act here and swallow any click.
      if (startedOpen && axis === null) {
        swallowClick = true;
        settle(false);
      }
      return;
    }
    const outcome = swipeOutcome(offset, element.clientWidth);
    if (outcome === "remove") {
      left.onAction();
      return;
    }
    settle(outcome === "open");
    if (outcome === "low") {
      right.onAction();
    }
  }

  front.addEventListener("pointerdown", (event) => {
    // A swipe's trailing click does not always arrive; never let it eat the
    // next tap.
    swallowClick = false;
    if (event.pointerType !== "touch") {
      return;
    }
    onTouch();
    gesture = {
      x: event.clientX,
      y: event.clientY,
      open: isOpen,
      axis: null,
      offset: isOpen ? -SWIPE_REVEAL_PX : 0,
    };
  });
  front.addEventListener("pointermove", (event) => {
    if (gesture === null) {
      return;
    }
    const dx = event.clientX - gesture.x;
    gesture.axis ??= swipeAxis(dx, event.clientY - gesture.y);
    if (gesture.axis !== "x") {
      return;
    }
    if (!front.hasPointerCapture(event.pointerId)) {
      front.setPointerCapture(event.pointerId);
    }
    swallowClick = true;
    gesture.offset = swipeOffset(dx, gesture.open, element.clientWidth);
    place(gesture.offset, true);
  });
  front.addEventListener("pointerup", finish);
  front.addEventListener("pointercancel", () => {
    gesture = null;
    settle(isOpen);
  });
  front.addEventListener(
    "click",
    (event) => {
      if (swallowClick) {
        swallowClick = false;
        event.stopImmediatePropagation();
        return;
      }
      // A tap on an open row closes it rather than activating it.
      if (isOpen) {
        event.stopImmediatePropagation();
        settle(false);
      }
    },
    { capture: true },
  );

  settle(open);
  return { element, close: () => settle(false) };
}
