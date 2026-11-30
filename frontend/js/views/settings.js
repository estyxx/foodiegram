// @ts-check

import {
  ApiError,
  addKitchen,
  getSettings,
  removeKitchen,
  renameKitchen,
  setCurrentKitchen,
} from "../api/client.js";

/** @typedef {import("../api/client.js").Kitchen} Kitchen */
/** @typedef {import("../api/client.js").Settings} Settings */

/**
 * @param {string} tag
 * @param {string} className
 * @param {string} [text]
 * @returns {HTMLElement}
 */
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) {
    node.className = className;
  }
  if (text !== undefined) {
    node.textContent = text;
  }
  return node;
}

/**
 * The words for a refused kitchen write: a clash or an empty name is the
 * person's to fix; anything else is the connection's.
 * @param {unknown} error
 * @returns {string}
 */
function kitchenError(error) {
  if (error instanceof ApiError && error.status === 422) {
    return "That name is empty or already used.";
  }
  return "Couldn't save that. Check the connection and try again.";
}

/**
 * Render the settings page (#settings): where you are, and your kitchens.
 * @param {HTMLElement} container
 */
export async function renderSettings(container) {
  /** @type {Settings} */
  let settings;
  try {
    settings = await getSettings();
  } catch {
    container.replaceChildren(el("p", "state-msg", "Could not load your settings."));
    return;
  }

  const state = {
    /** @type {number | null} The kitchen being renamed. */
    renameId: null,
    /** @type {number | null} The kitchen asking "really remove?". */
    confirmId: null,
    /** @type {string} */
    error: "",
    /** @type {string} */
    status: "",
  };

  /**
   * Run a write, take the settings it returns, and repaint.
   * @param {() => Promise<Settings>} write
   * @param {string} done What to announce once it lands.
   */
  async function apply(write, done) {
    try {
      settings = await write();
      state.error = "";
      state.status = done;
      state.renameId = null;
      state.confirmId = null;
    } catch (error) {
      state.error = kitchenError(error);
    }
    paint();
  }

  /** @returns {HTMLElement} */
  function renderWhere() {
    const section = el("section", "settings__section");
    section.setAttribute("aria-labelledby", "settings-where");
    const title = el("h2", "settings__heading", "Where I am");
    title.id = "settings-where";
    section.append(title);
    section.append(
      el(
        "p",
        "settings__hint",
        "The pantry opens on this kitchen, and Claude reads and adds to its cupboards. It stays until you switch back. The shopping list always counts what is at home.",
      ),
    );

    const group = el("div", "settings__card settings__choices");
    group.setAttribute("role", "radiogroup");
    group.setAttribute("aria-labelledby", "settings-where");
    for (const kitchen of settings.kitchens) {
      const option = el("label", "settings__choice");
      const radio = document.createElement("input");
      radio.type = "radio";
      radio.name = "current-kitchen";
      radio.className = "settings__radio";
      radio.checked = kitchen.is_current;
      radio.addEventListener("change", () => {
        void apply(() => setCurrentKitchen(kitchen.id), `You are now at ${kitchen.name}.`);
      });
      option.append(radio, el("span", "settings__choice-name", kitchen.name));
      if (kitchen.is_home) {
        option.append(el("span", "settings__tag", "Home"));
      }
      group.append(option);
    }
    section.append(group);
    return section;
  }

  /**
   * @param {Kitchen} kitchen
   * @returns {HTMLLIElement}
   */
  function renderKitchenRow(kitchen) {
    const li = document.createElement("li");
    li.className = "settings__row";

    if (state.renameId === kitchen.id) {
      const form = document.createElement("form");
      form.className = "settings__rename";
      const label = el("label", "settings__field");
      label.append(el("span", "visually-hidden", `New name for ${kitchen.name}`));
      const input = document.createElement("input");
      input.type = "text";
      input.className = "settings__input";
      input.value = kitchen.name;
      input.required = true;
      label.append(input);
      const save = el("button", "settings__button settings__button--primary", "Save");
      save.setAttribute("type", "submit");
      const cancel = el("button", "settings__button", "Cancel");
      cancel.setAttribute("type", "button");
      cancel.addEventListener("click", () => {
        state.renameId = null;
        paint();
      });
      form.append(label, save, cancel);
      form.addEventListener("submit", (event) => {
        event.preventDefault();
        const name = input.value.trim();
        void apply(() => renameKitchen(kitchen.id, name), `Renamed to ${name}.`);
      });
      li.append(form);
      queueMicrotask(() => input.focus());
      return li;
    }

    if (state.confirmId === kitchen.id) {
      li.append(
        el("span", "settings__confirm", `Remove ${kitchen.name}? What it holds moves to Home.`),
      );
      const yes = el("button", "settings__button settings__button--danger", "Remove");
      yes.setAttribute("type", "button");
      yes.addEventListener("click", () => {
        void apply(
          () => removeKitchen(kitchen.id),
          `${kitchen.name} removed; its items are now at Home.`,
        );
      });
      const no = el("button", "settings__button", "Keep");
      no.setAttribute("type", "button");
      no.addEventListener("click", () => {
        state.confirmId = null;
        paint();
      });
      li.append(yes, no);
      queueMicrotask(() => no.focus());
      return li;
    }

    li.append(el("span", "settings__row-name", kitchen.name));
    if (kitchen.is_home) {
      li.append(el("span", "settings__tag", "Home"));
    }
    const rename = el("button", "settings__button", "Rename");
    rename.setAttribute("type", "button");
    rename.setAttribute("aria-label", `Rename ${kitchen.name}`);
    rename.addEventListener("click", () => {
      state.renameId = kitchen.id;
      state.confirmId = null;
      paint();
    });
    li.append(rename);
    if (!kitchen.is_home) {
      const remove = el("button", "settings__button settings__button--danger", "Remove");
      remove.setAttribute("type", "button");
      remove.setAttribute("aria-label", `Remove ${kitchen.name}`);
      remove.addEventListener("click", () => {
        state.confirmId = kitchen.id;
        state.renameId = null;
        paint();
      });
      li.append(remove);
    }
    return li;
  }

  /** @returns {HTMLElement} */
  function renderKitchens() {
    const section = el("section", "settings__section");
    section.setAttribute("aria-labelledby", "settings-kitchens");
    const title = el("h2", "settings__heading", "Kitchens");
    title.id = "settings-kitchens";
    section.append(title);
    section.append(
      el(
        "p",
        "settings__hint",
        "Each kitchen keeps its own pantry, so what you add at your parents' never touches your own shelves.",
      ),
    );

    const card = el("div", "settings__card");
    const list = el("ul", "settings__rows");
    list.append(...settings.kitchens.map(renderKitchenRow));
    card.append(list);

    const form = document.createElement("form");
    form.className = "settings__add";
    const label = el("label", "settings__field");
    label.append(el("span", "visually-hidden", "New kitchen name"));
    const input = document.createElement("input");
    input.type = "text";
    input.className = "settings__input";
    input.placeholder = "Add a kitchen, e.g. Mamma e papà";
    input.required = true;
    label.append(input);
    const add = el("button", "settings__button settings__button--primary", "Add");
    add.setAttribute("type", "submit");
    form.append(label, add);
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const name = input.value.trim();
      void apply(() => addKitchen(name), `${name} added.`);
    });
    card.append(form);
    section.append(card);
    return section;
  }

  function paint() {
    const page = el("div", "settings");
    page.append(el("h1", "settings__title", "Settings"));

    const live = el("p", "settings__status");
    live.setAttribute("role", "status");
    live.textContent = state.status;
    page.append(live);
    if (state.error) {
      const error = el("p", "state-msg state-msg--error", state.error);
      error.setAttribute("role", "alert");
      page.append(error);
    }

    page.append(renderWhere(), renderKitchens());
    container.replaceChildren(page);
  }

  paint();
}
