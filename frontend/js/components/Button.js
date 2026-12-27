// @ts-check

import { el } from "../lib/dom.js";

/** @typedef {"plain" | "primary" | "quiet" | "danger"} ButtonKind */

/**
 * A button with a text label. When its action returns a promise it turns itself
 * off until that settles, so a double tap is one.
 * @param {object} props
 * @param {string} props.label
 * @param {() => void | Promise<void>} [props.onClick] Left out on a submit
 *   button, whose form does the work.
 * @param {ButtonKind} [props.kind]
 * @param {"button" | "submit"} [props.type]
 * @param {string} [props.name] What a screen reader says, when the label alone
 *   is not enough ("Rename" of which kitchen?).
 * @returns {HTMLButtonElement}
 */
export function Button({ label, onClick, kind = "plain", type = "button", name }) {
  const button = el("button", kind === "plain" ? "btn" : `btn btn--${kind}`, label);
  button.type = type;
  if (name !== undefined) {
    button.setAttribute("aria-label", name);
  }
  if (onClick) {
    button.addEventListener("click", async () => {
      const pending = onClick();
      // Turning off a button that is done already would drop its focus.
      if (!(pending instanceof Promise)) {
        return;
      }
      button.disabled = true;
      try {
        await pending;
      } finally {
        button.disabled = false;
      }
    });
  }
  return button;
}
