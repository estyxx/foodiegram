// @ts-check

/** How far a row slides to show its Remove button, in px. */
export const SWIPE_REVEAL_PX = 88;

/** Movement before a touch is read as a horizontal or vertical gesture, in px. */
export const SWIPE_LOCK_PX = 10;

/** How far right a row must slide for letting go to mark it running low, in px. */
export const SWIPE_LOW_PX = 88;

/** The furthest a row slides right; past the mark it just stops. */
const SWIPE_LOW_MAX_PX = 120;

/** Share of the row's width past which letting go removes it outright. */
export const SWIPE_FULL_RATIO = 0.6;

/**
 * Which way a touch is going, once it has moved far enough to tell: "x" for a
 * swipe, "y" for a scroll, or null while it is still too short to call.
 * @param {number} dx
 * @param {number} dy
 * @returns {"x" | "y" | null}
 */
export function swipeAxis(dx, dy) {
  if (Math.abs(dx) < SWIPE_LOCK_PX && Math.abs(dy) < SWIPE_LOCK_PX) {
    return null;
  }
  return Math.abs(dx) > Math.abs(dy) ? "x" : "y";
}

/**
 * Where the row sits while a finger drags it: no further left than its own
 * width, and only a short way right (to mark it low), never right from open.
 * @param {number} dx Finger movement since the touch began (left is negative).
 * @param {boolean} startedOpen Whether the row was already slid open.
 * @param {number} width The row's width in px.
 * @returns {number} The row's x offset in px (negative is left).
 */
export function swipeOffset(dx, startedOpen, width) {
  const base = startedOpen ? -SWIPE_REVEAL_PX : 0;
  const most = startedOpen ? 0 : SWIPE_LOW_MAX_PX;
  return Math.min(most, Math.max(-width, base + dx));
}

/**
 * What letting go at an offset does: toggle running low past the mark on the
 * right; on the left, remove after a long swipe, stay open past half the
 * button, otherwise slide back.
 * @param {number} offset The row's x offset in px when the finger lifts.
 * @param {number} width The row's width in px.
 * @returns {"low" | "remove" | "open" | "closed"}
 */
export function swipeOutcome(offset, width) {
  if (offset >= SWIPE_LOW_PX) {
    return "low";
  }
  const travel = -offset;
  if (width > 0 && travel >= width * SWIPE_FULL_RATIO) {
    return "remove";
  }
  return travel >= SWIPE_REVEAL_PX / 2 ? "open" : "closed";
}
