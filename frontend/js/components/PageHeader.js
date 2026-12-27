// @ts-check

import { el } from "../lib/dom.js";

/**
 * The top of every page: where you are, and what you can do there.
 * @param {object} props
 * @param {string | (string | HTMLElement)[]} props.title
 * @param {string} [props.intro] A sentence below.
 * @param {{ label: string, href: string }} [props.back] The page this belongs to.
 * @param {HTMLElement[]} [props.actions]
 * @returns {HTMLElement}
 */
export function PageHeader({ title, intro, back, actions = [] }) {
  const header = el("header", "page-header");
  const words = el("div", "page-header__words");
  if (back) {
    const link = el("a", "page-header__back", `‹ ${back.label}`);
    link.href = back.href;
    words.append(link);
  }
  const heading = el("h1", "page-header__title");
  heading.append(...[title].flat());
  words.append(heading);
  if (intro) {
    words.append(el("p", "page-header__intro", intro));
  }
  header.append(words);
  if (actions.length > 0) {
    const row = el("div", "page-header__actions");
    row.append(...actions);
    header.append(row);
  }
  return header;
}
