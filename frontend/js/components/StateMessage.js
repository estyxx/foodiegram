// @ts-check

import { el } from "../lib/dom.js";

/**
 * The line a page shows in place of content: loading, empty, or gone wrong.
 * @param {string} text
 * @param {"plain" | "error" | "note"} [kind] note is the small print under
 *   another message.
 * @returns {HTMLParagraphElement}
 */
export function StateMessage(text, kind = "plain") {
  return el("p", kind === "plain" ? "state-msg" : `state-msg state-msg--${kind}`, text);
}
