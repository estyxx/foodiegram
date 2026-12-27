// @ts-check

import { el } from "../lib/dom.js";
import { IconButton } from "./IconButton.js";

/**
 * @typedef {object} DialogView
 * @property {HTMLDialogElement} element
 * @property {HTMLElement} body Where the content goes, under the title.
 * @property {(head: { title: string, kicker?: string }) => void} setHead
 * @property {() => void} open
 * @property {() => void} close
 */

/**
 * The frame every dialog shares: a small line over a title, a close button and
 * a body that scrolls. A native modal <dialog>, so focus stays inside and
 * Escape closes it.
 * @param {object} props
 * @param {string} props.name A class, and the start of the title's id.
 * @param {() => void} props.onClose Runs however it closes.
 * @param {"center" | "drawer"} [props.kind] A drawer sits on the right, and at the
 *   bottom on a phone.
 * @param {boolean} [props.holdsText] A tap outside must not lose what was typed.
 * @returns {DialogView}
 */
export function Dialog({ name, onClose, kind = "center", holdsText = false }) {
  const element = el("dialog", `dialog dialog--${kind} ${name}`);
  element.setAttribute("aria-labelledby", `${name}-title`);

  const kicker = el("p", "dialog__kicker");
  const title = el("h2", "dialog__title");
  title.id = `${name}-title`;
  const titles = el("div", "dialog__titles");
  titles.append(kicker, title);
  const head = el("div", "dialog__head");
  head.append(
    titles,
    IconButton({ glyph: "×", name: "Close", framed: true, onClick: () => element.close() }),
  );
  const body = el("div", "dialog__body");
  element.append(head, body);

  element.addEventListener("close", onClose);
  if (!holdsText) {
    // A click on the backdrop lands on the dialog itself; its head and body
    // cover the rest of it.
    element.addEventListener("click", (event) => {
      if (event.target === element) {
        element.close();
      }
    });
  }

  return {
    element,
    body,
    setHead(next) {
      title.textContent = next.title;
      kicker.textContent = next.kicker ?? "";
      kicker.hidden = !next.kicker;
    },
    open() {
      element.showModal();
    },
    close() {
      element.close();
    },
  };
}
