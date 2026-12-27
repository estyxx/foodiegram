// @ts-check

import { displayTitle } from "../lib/format.js";
import { categoryFieldset, lines } from "../lib/recipeForm.js";
import { Button } from "./Button.js";
import { Dialog } from "./Dialog.js";
import { TextArea, TextField } from "./Field.js";
import { StateMessage } from "./StateMessage.js";

/** @typedef {import("../api/client.js").RecipeDetail} RecipeDetail */
/** @typedef {import("../api/client.js").RecipeDraft} RecipeDraft */

/**
 * @typedef {object} CustomRecipeRequest
 * @property {RecipeDetail | null} base The recipe this is a version of, or null.
 * @property {string} slotLabel Where it will go, e.g. "mar 27 ott · Lunch".
 * @property {(draft: RecipeDraft) => Promise<void>} onSave Saves and slots it.
 */

/**
 * @typedef {object} CustomRecipeDialogView
 * @property {HTMLDialogElement} element
 * @property {(request: CustomRecipeRequest) => Promise<boolean>} open
 *   Resolves true once saved, false if cancelled.
 */

/**
 * "My version of…" (D23 from the web): a modal form prefilled from the base
 * recipe, whose Mediterranean categories the user sets by hand.
 * @returns {CustomRecipeDialogView}
 */
export function CustomRecipeDialog() {
  /** @type {(saved: boolean) => void} */
  let settle = () => {};
  let saved = false;
  const dialog = Dialog({
    name: "custom-recipe",
    onClose: () => settle(saved),
    holdsText: true,
  });

  return {
    element: dialog.element,
    open(request) {
      saved = false;
      dialog.setHead({
        title: request.base ? `My version of “${displayTitle(request.base)}”` : "Write my own",
      });
      dialog.body.replaceChildren(
        buildForm(request, () => {
          saved = true;
          dialog.close();
        }, () => dialog.close()),
      );
      dialog.open();
      const first = dialog.body.querySelector("input");
      if (first instanceof HTMLElement) {
        first.focus();
      }
      return new Promise((resolve) => {
        settle = resolve;
      });
    },
  };
}

/**
 * @param {CustomRecipeRequest} request
 * @param {() => void} onDone
 * @param {() => void} onCancel
 * @returns {HTMLFormElement}
 */
function buildForm(request, onDone, onCancel) {
  const { base } = request;
  const form = document.createElement("form");
  form.className = "custom-recipe__form";
  form.noValidate = true;

  const where = document.createElement("p");
  where.className = "custom-recipe__where";
  where.textContent = `Saved to your library, then added to ${request.slotLabel}.`;

  const title = TextField({ label: "Title", value: base?.title ?? "" });
  const ingredients = TextArea({
    label: "Ingredients (one per line)",
    value: (base?.ingredients ?? []).join("\n"),
  });
  const method = TextArea({
    label: "Method (one step per line, optional)",
    value: (base?.instructions ?? []).join("\n"),
  });
  const categories = categoryFieldset(base?.mediterranean_categories ?? []);

  const error = StateMessage("", "error");
  error.setAttribute("role", "alert");
  error.hidden = true;

  const save = Button({ label: "Save & add", kind: "primary", type: "submit" });
  const cancel = Button({ label: "Cancel", kind: "quiet", onClick: onCancel });

  const actions = document.createElement("div");
  actions.className = "custom-recipe__actions";
  actions.append(save, cancel);

  form.append(
    where,
    title.element,
    ingredients.element,
    method.element,
    categories.element,
    error,
    actions,
  );

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const draft = {
      title: title.control.value.trim(),
      ingredients: lines(ingredients.control.value),
      instructions: lines(method.control.value),
      mediterranean_categories: categories.read(),
      inspired_by: base ? [base.code] : [],
    };
    const problem =
      draft.title === ""
        ? "Give it a title."
        : draft.ingredients.length === 0
          ? "Add at least one ingredient."
          : "";
    error.hidden = problem === "";
    error.textContent = problem;
    if (problem !== "") {
      return;
    }
    save.disabled = true;
    save.textContent = "Saving…";
    try {
      await request.onSave(draft);
      onDone();
    } catch {
      error.hidden = false;
      error.textContent = "Couldn’t save it — try again.";
      save.disabled = false;
      save.textContent = "Save & add";
    }
  });
  return form;
}
