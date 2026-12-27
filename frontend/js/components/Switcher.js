// @ts-check

import { el } from "../lib/dom.js";

let groups = 0;

/**
 * @typedef {object} SwitcherView
 * @property {HTMLFieldSetElement} element
 * @property {(value: string) => void} select Show a choice without announcing it
 *   to onChange.
 * @property {Map<string, HTMLInputElement>} inputs The radio of each value.
 */

/**
 * One choice out of a few, all visible. Radio buttons underneath, so arrow keys
 * and screen readers work as they do everywhere else.
 * @param {object} props
 * @param {string} props.label
 * @param {readonly { value: string, label: string | HTMLElement[] }[]} props.options
 * @param {string} props.value
 * @param {(value: string) => void} props.onChange
 * @param {boolean} [props.hideLabel] Keep the label for screen readers only.
 * @returns {SwitcherView}
 */
export function Switcher({ label, options, value, onChange, hideLabel = false }) {
  groups += 1;
  const element = el("fieldset", "switcher-field");
  const track = el("div", "switcher");
  /** @type {Map<string, HTMLInputElement>} */
  const inputs = new Map();
  for (const option of options) {
    const radio = el("input", "switcher__radio");
    radio.type = "radio";
    radio.name = `switcher-${groups}`;
    radio.value = option.value;
    radio.checked = option.value === value;
    radio.addEventListener("change", () => onChange(option.value));
    inputs.set(option.value, radio);
    const item = el("label", "switcher__option");
    item.append(radio, ...[option.label].flat());
    track.append(item);
  }
  element.append(el("legend", hideLabel ? "visually-hidden" : "field__label", label), track);
  return {
    element,
    inputs,
    select(next) {
      for (const [key, radio] of inputs) {
        radio.checked = key === next;
      }
    },
  };
}
