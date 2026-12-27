// @ts-check

import { el } from "../lib/dom.js";

/**
 * @template {HTMLElement} T
 * @typedef {object} FieldView
 * @property {HTMLLabelElement} element
 * @property {T} control
 */

/**
 * @template {HTMLElement} T
 * @param {string} label
 * @param {boolean} hideLabel
 * @param {T} control
 * @returns {FieldView<T>}
 */
function labelled(label, hideLabel, control) {
  const element = el("label", "field");
  element.append(el("span", hideLabel ? "visually-hidden" : "field__label", label), control);
  return { element, control };
}

/**
 * A labelled one-line input.
 * @param {object} props
 * @param {string} props.label
 * @param {string} [props.value]
 * @param {"text" | "date"} [props.type]
 * @param {string} [props.placeholder]
 * @param {boolean} [props.hideLabel] Keep the label for screen readers only.
 * @returns {FieldView<HTMLInputElement>}
 */
export function TextField({
  label,
  value = "",
  type = "text",
  placeholder = "",
  hideLabel = false,
}) {
  const control = el("input", "field__control");
  control.type = type;
  control.value = value;
  control.placeholder = placeholder;
  return labelled(label, hideLabel, control);
}

/**
 * A labelled box for several lines.
 * @param {object} props
 * @param {string} props.label
 * @param {string} [props.value]
 * @param {number} [props.rows]
 * @param {string} [props.placeholder]
 * @param {boolean} [props.hideLabel] Keep the label for screen readers only.
 * @returns {FieldView<HTMLTextAreaElement>}
 */
export function TextArea({
  label,
  value = "",
  rows = 5,
  placeholder = "",
  hideLabel = false,
}) {
  const control = el("textarea", "field__control");
  control.value = value;
  control.rows = rows;
  control.placeholder = placeholder;
  return labelled(label, hideLabel, control);
}

/**
 * A labelled choice from a list.
 * @param {object} props
 * @param {string} props.label
 * @param {readonly (readonly [value: string, label: string])[]} props.options
 * @param {string} [props.value]
 * @param {(value: string) => void} [props.onChange]
 * @returns {FieldView<HTMLSelectElement>}
 */
export function SelectField({ label, options, value = "", onChange }) {
  const control = el("select", "field__control");
  for (const [key, text] of options) {
    const option = el("option", "", text);
    option.value = key;
    control.append(option);
  }
  control.value = value;
  if (onChange) {
    control.addEventListener("change", () => onChange(control.value));
  }
  return labelled(label, false, control);
}
