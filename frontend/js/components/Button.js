// @ts-check

import { el } from "../lib/dom.js";

/**
 * A button that turns itself off while its action runs, so a double tap is one.
 * @param {object} props
 * @param {string} props.label
 * @param {() => void | Promise<void>} props.onClick
 * @param {"primary" | "plain" | "quiet"} [props.kind]
 * @returns {HTMLButtonElement}
 */
export function Button({ label, onClick, kind = "plain" }) {
  const classes = { primary: "btn btn--primary", plain: "btn", quiet: "btn-ghost" };
  const button = el("button", classes[kind], label);
  button.type = "button";
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      await onClick();
    } finally {
      button.disabled = false;
    }
  });
  return button;
}
