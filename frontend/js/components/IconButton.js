// @ts-check

import { el } from "../lib/dom.js";

/**
 * A square button that shows one glyph and speaks its name.
 * @param {object} props
 * @param {string} props.glyph
 * @param {string} props.name What a screen reader says.
 * @param {() => void} props.onClick
 * @param {boolean} [props.framed] Draw the border, for a button that stands alone.
 * @returns {HTMLButtonElement}
 */
export function IconButton({ glyph, name, onClick, framed = false }) {
  const button = el("button", framed ? "icon-btn icon-btn--framed" : "icon-btn", glyph);
  button.type = "button";
  button.setAttribute("aria-label", name);
  button.addEventListener("click", onClick);
  return button;
}
