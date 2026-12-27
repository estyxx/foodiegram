// @ts-check

import { Button } from "./components/Button.js";
import { CategoryChip } from "./components/CategoryChip.js";
import { Dialog } from "./components/Dialog.js";
import { SelectField, TextArea, TextField } from "./components/Field.js";
import { IconButton } from "./components/IconButton.js";
import { ProteinChip } from "./components/ProteinChip.js";
import { StateMessage } from "./components/StateMessage.js";
import { SwipeRow } from "./components/SwipeRow.js";
import { Switcher } from "./components/Switcher.js";
import { WeekStepper } from "./components/WeekStepper.js";
import { CATEGORY_ORDER } from "./lib/categories.js";
import { el } from "./lib/dom.js";
import { LOCATIONS } from "./lib/pantryModel.js";

/** @typedef {import("./components/Button.js").ButtonKind} ButtonKind */

const KINDS = /** @type {ButtonKind[]} */ (["primary", "plain", "quiet", "danger"]);
const BUSY_MS = 1500;

/** Nothing to do: the catalogue only shows how a component looks. */
function noop() {}

/**
 * A button that opens an example dialog.
 * @param {"center" | "drawer"} kind
 * @returns {HTMLElement}
 */
function dialogExample(kind) {
  const dialog = Dialog({ name: `example-${kind}`, kind, onClose: noop });
  dialog.setHead({ kicker: "Fri 25 Dec · Lunch", title: "Add a dish" });
  dialog.body.append(el("p", "catalogue__dialog", "The content scrolls under the title."));
  const box = el("div", "");
  box.append(Button({ label: `Open ${kind}`, onClick: dialog.open }), dialog.element);
  return box;
}

/**
 * @param {string} title
 * @param {...HTMLElement[]} rows
 * @returns {HTMLElement}
 */
function section(title, ...rows) {
  const box = el("section", "catalogue__section");
  box.append(el("h2", "", title));
  for (const items of rows) {
    const row = el("div", "catalogue__row");
    row.append(...items);
    box.append(row);
  }
  return box;
}

/**
 * @param {ButtonKind} kind
 * @returns {HTMLButtonElement}
 */
function disabledButton(kind) {
  const button = Button({ label: `${kind}, off`, kind });
  button.disabled = true;
  return button;
}

const stepper = WeekStepper({ onPrevious: noop, onNext: noop });
stepper.setRange("21 dic – 27 dic");

document
  .getElementById("catalogue")
  ?.append(
    section(
      "Button",
      KINDS.map((kind) => Button({ label: kind, kind })),
      KINDS.map(disabledButton),
      [
        Button({
          label: "Busy while it works",
          onClick: () => new Promise((done) => window.setTimeout(done, BUSY_MS)),
        }),
      ],
    ),
    section("IconButton", [
      IconButton({ glyph: "×", name: "Close", onClick: noop }),
      IconButton({ glyph: "×", name: "Close", onClick: noop, framed: true }),
    ]),
    section(
      "CategoryChip",
      CATEGORY_ORDER.map((key) => CategoryChip(key)),
      CATEGORY_ORDER.map((key) => CategoryChip(key, { small: true })),
    ),
    section("ProteinChip", [
      ProteinChip({ category: "fish", servings: 1 }),
      ProteinChip({ category: "legumes", servings: 0.5 }),
      ProteinChip({ category: "eggs", servings: 2 }),
    ]),
    section("Dialog", [dialogExample("center"), dialogExample("drawer")]),
    section("Field", [
      TextField({ label: "Quantity", placeholder: "e.g. mezzo barattolo" }).element,
      TextField({ label: "Best before", type: "date" }).element,
      SelectField({
        label: "Course",
        options: [
          ["", "Any"],
          ["main", "Main"],
        ],
      }).element,
      TextArea({ label: "Method", value: "Lessa i ceci.", rows: 2 }).element,
    ]),
    section("SwipeRow", [
      SwipeRow({
        front: el("p", "catalogue__swipe", "Latte: swipe me with a finger"),
        left: { label: "Remove", name: "Remove Latte", onAction: noop },
        right: { label: "Low", onAction: noop },
        open: false,
        onOpenChange: noop,
        onTouch: noop,
      }).element,
    ]),
    section("Switcher", [
      Switcher({
        label: "Where",
        options: LOCATIONS.map(([value, label]) => ({ value, label })),
        value: "fridge",
        onChange: noop,
      }).element,
    ]),
    section("WeekStepper", [stepper.element]),
    section(
      "StateMessage",
      [StateMessage("Loading your week…")],
      [StateMessage("Couldn't save that. Try again.", "error")],
      [StateMessage("A protein filter also hides recipes with none recorded.", "note")],
    ),
  );
