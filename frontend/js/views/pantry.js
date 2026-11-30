// @ts-check

import {
  addPantryItem,
  deletePantryItem,
  getPantry,
  getSettings,
  guessPantryItem,
  updatePantryItem,
} from "../api/client.js";
import {
  FOOD_GROUPS,
  LOCATIONS,
  expiryNote,
  expiryStatus,
  foodGroupLabel,
  foodGroupShort,
  isoOffset,
  locationLabel,
  sections,
  summaryLine,
  useSoon,
} from "../lib/pantryModel.js";
import {
  SWIPE_REVEAL_PX,
  swipeAxis,
  swipeOffset,
  swipeOutcome,
} from "../lib/swipe.js";

/** @typedef {import("../api/client.js").PantryItem} PantryItem */
/** @typedef {import("../api/client.js").Kitchen} Kitchen */

const TOAST_MS = 7000;
/** How the shelves are grouped, remembered per device. */
const GROUP_BY_KEY = "dispensa.pantry.groupBy";
/** Wait this long after typing stops before asking the server to guess. */
const GUESS_DELAY_MS = 250;

/**
 * @typedef {object} ItemDraft
 * @property {string} name
 * @property {string} location
 * @property {string} food_group "" until guessed or chosen.
 * @property {boolean} placeChosen The person picked the place; never overwrite it.
 * @property {boolean} groupChosen The person picked the group; never overwrite it.
 * @property {string} quantity
 * @property {string} expires
 * @property {boolean} running_low
 */

/**
 * @returns {ItemDraft}
 */
function emptyDraft() {
  return {
    name: "",
    location: "pantry",
    food_group: "",
    placeChosen: false,
    groupChosen: false,
    quantity: "",
    expires: "",
    running_low: false,
  };
}

/**
 * @returns {import("../lib/pantryModel.js").GroupBy}
 */
function readGroupBy() {
  try {
    return window.localStorage.getItem(GROUP_BY_KEY) === "place" ? "place" : "type";
  } catch {
    return "type";
  }
}

/**
 * @param {import("../lib/pantryModel.js").GroupBy} value
 */
function saveGroupBy(value) {
  try {
    window.localStorage.setItem(GROUP_BY_KEY, value);
  } catch {
    // Blocked storage: the choice lasts for this visit only.
  }
}

/**
 * A labelled select of the food groups.
 * @param {string} label
 * @param {string} current "" offers "Guess from the name" first.
 * @param {(value: string) => void} onPick
 * @returns {{ field: HTMLElement, select: HTMLSelectElement }}
 */
function groupSelect(label, current, onPick) {
  const wrapper = el("label", "pantry__field");
  wrapper.append(el("span", "pantry__field-label", label));
  const select = document.createElement("select");
  select.className = "pantry__input pantry__select";
  if (current === "") {
    const guess = document.createElement("option");
    guess.value = "";
    guess.textContent = "Guess from the name";
    select.append(guess);
  }
  for (const [value, text] of FOOD_GROUPS) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = text;
    select.append(option);
  }
  select.value = current;
  select.addEventListener("change", () => onPick(select.value));
  wrapper.append(select);
  return { field: wrapper, select };
}
const STAPLES = ["olio extravergine", "sale", "pasta", "ceci secchi", "passata di pomodoro"];
const QUICK_DATES = /** @type {const} */ ([
  ["No date", null],
  ["+3 days", 3],
  ["+1 week", 7],
  ["+1 month", 30],
]);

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
 * A down chevron, decorative.
 * @returns {SVGElement}
 */
function chevron() {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 14 14");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "pantry__chevron");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", "M3.5 5.5L7 9l3.5-3.5");
  svg.append(path);
  return svg;
}

/**
 * A four-way segmented location picker. Returns the fieldset plus a getter.
 * @param {string} legend
 * @param {string} current
 * @param {(value: string) => void} onPick
 * @returns {HTMLFieldSetElement}
 */
function segmentedLocation(legend, current, onPick) {
  const fieldset = document.createElement("fieldset");
  fieldset.className = "pantry__seg-set";
  const caption = el("legend", "pantry__field-label", legend);
  const group = el("div", "pantry__seg");
  const name = `loc-${Math.random().toString(36).slice(2, 8)}`;
  for (const [value, label] of LOCATIONS) {
    const option = document.createElement("label");
    option.className = "pantry__seg-btn";
    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = name;
    radio.value = value;
    radio.checked = value === current;
    radio.className = "pantry__seg-radio";
    radio.addEventListener("change", () => onPick(value));
    option.append(radio, document.createTextNode(label));
    group.append(option);
  }
  fieldset.append(caption, group);
  return fieldset;
}

/**
 * A labelled text/date input inside its own field wrapper.
 * @param {string} label
 * @param {string} type
 * @param {string} value
 * @param {string} [placeholder]
 * @returns {{ field: HTMLElement, input: HTMLInputElement }}
 */
function field(label, type, value, placeholder) {
  const wrapper = el("label", "pantry__field");
  wrapper.append(el("span", "pantry__field-label", label));
  const input = document.createElement("input");
  input.type = type;
  input.value = value;
  input.className = "pantry__input";
  if (placeholder) {
    input.placeholder = placeholder;
  }
  wrapper.append(input);
  return { field: wrapper, input };
}

/**
 * Render the pantry page (#pantry) with its own local state.
 * @param {HTMLElement} container
 */
export async function renderPantry(container) {
  const today = new Date();

  /**
   * @typedef {object} Toast
   * @property {string} message
   * @property {(() => void) | null} undo
   */

  const state = {
    /** @type {PantryItem[]} */
    items: [],
    /** @type {number | null} */
    editId: null,
    /** @type {ItemDraft} */
    editDraft: emptyDraft(),
    /** @type {ItemDraft} */
    addDraft: emptyDraft(),
    /** @type {import("../lib/pantryModel.js").GroupBy} */
    groupBy: readGroupBy(),
    addOpen: false,
    expOpen: false,
    /** @type {number | null} */
    flashId: null,
    /** @type {number | null} The row slid open to show its Remove button. */
    swipedId: null,
    /** @type {Toast | null} */
    toast: null,
    /** @type {Kitchen[]} */
    kitchens: [],
    /** @type {number | null} The kitchen on screen; where you are, unless you look elsewhere. */
    viewingId: null,
  };
  /** @type {ReturnType<typeof setTimeout> | undefined} */
  let toastTimer;

  try {
    const settings = await getSettings();
    state.kitchens = settings.kitchens;
    state.viewingId = settings.current_kitchen_id;
    state.items = await getPantry(state.viewingId);
  } catch {
    container.replaceChildren(stateMsg("Could not load the pantry."));
    return;
  }

  /**
   * @param {string} message
   * @param {(() => void) | null} undo
   */
  function showToast(message, undo) {
    state.toast = { message, undo };
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      state.toast = null;
      state.flashId = null;
      paint();
    }, TOAST_MS);
  }

  /** Reload from the server after an unexpected write failure. */
  async function resync() {
    try {
      state.items = await getPantry(state.viewingId);
    } catch {
      // Keep the optimistic view; a later action will retry.
    }
    paint();
  }

  /**
   * @param {PantryItem} item
   */
  function openEditor(item) {
    if (item.id === null) {
      return;
    }
    state.editId = item.id;
    state.swipedId = null;
    state.editDraft = {
      name: item.name,
      location: item.location,
      food_group: item.food_group ?? "unknown",
      placeChosen: true,
      groupChosen: true,
      quantity: item.quantity,
      expires: item.expires ?? "",
      running_low: item.running_low ?? false,
    };
    paint();
  }

  function closeEditor() {
    state.editId = null;
    paint();
  }

  /**
   * @param {PantryItem} item
   */
  function saveEditor(item) {
    if (item.id === null) {
      return;
    }
    const id = item.id;
    const next = state.editDraft;
    const name = next.name.trim();
    if (name === "") {
      return;
    }
    const moved = next.location !== item.location;
    const updated = {
      ...item,
      name,
      location: next.location,
      food_group: next.food_group,
      quantity: next.quantity.trim(),
      expires: next.expires || null,
      running_low: next.running_low,
    };
    state.items = state.items.map((row) => (row.id === id ? updated : row));
    state.editId = null;
    state.flashId = id;
    const message = moved ? `${name} moved to ${locationLabel(next.location)}.` : `${name} saved.`;
    showToast(
      message,
      moved
        ? () => {
            state.items = state.items.map((row) =>
              row.id === id ? { ...row, location: item.location } : row,
            );
            state.flashId = id;
            state.toast = null;
            paint();
            void updatePantryItem(id, { location: item.location }).catch(resync);
          }
        : null,
    );
    paint();
    void updatePantryItem(id, {
      name,
      location: next.location,
      food_group: next.food_group,
      quantity: next.quantity.trim(),
      expires: next.expires || null,
      running_low: next.running_low,
    }).catch(resync);
  }

  /**
   * Mark an item running low, or back in stock. Low items go on the Home
   * shopping list; Undo puts it back as it was.
   * @param {PantryItem} item
   */
  function toggleLow(item) {
    if (item.id === null) {
      return;
    }
    const id = item.id;
    const low = !item.running_low;
    /** @param {boolean} value */
    const apply = (value) => {
      state.items = state.items.map((row) =>
        row.id === id ? { ...row, running_low: value } : row,
      );
      state.flashId = id;
      paint();
      void updatePantryItem(id, { running_low: value }).catch(resync);
    };
    state.swipedId = null;
    showToast(
      low ? `${item.name} is running low. It is on the shopping list.` : `${item.name} is back in stock.`,
      () => {
        state.toast = null;
        apply(!low);
      },
    );
    apply(low);
  }

  /**
   * @param {PantryItem} item
   */
  function removeItem(item) {
    if (item.id === null) {
      return;
    }
    const id = item.id;
    const snapshot = item;
    state.items = state.items.filter((row) => row.id !== id);
    state.editId = null;
    state.swipedId = null;
    const kitchenId = state.viewingId;
    showToast(`${item.name} removed.`, () => {
      state.toast = null;
      void addPantryItem(
        {
          name: snapshot.name,
          kind: snapshot.kind,
          location: snapshot.location,
          food_group: snapshot.food_group,
          quantity: snapshot.quantity,
          expires: snapshot.expires,
        },
        kitchenId,
      )
        .then((created) => {
          state.items = [...state.items, created];
          state.flashId = created.id;
          paint();
        })
        .catch(resync);
    });
    paint();
    void deletePantryItem(id).catch(resync);
  }

  /**
   * Add a draft. A group or place nobody chose or guessed yet is left out, and
   * the server guesses it from the name.
   * @param {ItemDraft} draft
   */
  function addDraft(draft) {
    const name = draft.name.trim();
    if (name === "") {
      return;
    }
    state.addDraft = emptyDraft();
    /** @type {{ name: string, kind: string, location?: string, food_group?: string, quantity: string, expires: string | null }} */
    const body = {
      name,
      kind: "fresh",
      quantity: draft.quantity.trim(),
      expires: draft.expires || null,
    };
    if (draft.food_group !== "") {
      body.food_group = draft.food_group;
    }
    if (draft.placeChosen || draft.food_group !== "") {
      body.location = draft.location;
    }
    void addPantryItem(body, state.viewingId)
      .then((created) => {
        state.items = [...state.items, created];
        state.flashId = created.id;
        const where =
          state.groupBy === "type"
            ? foodGroupLabel(created.food_group)
            : locationLabel(created.location);
        showToast(`${name} added to ${where}.`, () => {
          state.toast = null;
          if (created.id !== null) {
            const id = created.id;
            state.items = state.items.filter((row) => row.id !== id);
            paint();
            void deletePantryItem(id).catch(resync);
          }
        });
        paint();
      })
      .catch(resync);
  }

  /**
   * Look at another kitchen's shelves without changing where you are.
   * @param {number} kitchenId
   */
  async function viewKitchen(kitchenId) {
    if (kitchenId === state.viewingId) {
      return;
    }
    try {
      const items = await getPantry(kitchenId);
      state.viewingId = kitchenId;
      state.items = items;
      state.editId = null;
      state.swipedId = null;
      state.toast = null;
    } catch {
      // Keep the kitchen on screen; the next tap retries.
    }
    paint();
  }

  // ---- rendering ----------------------------------------------------------

  /**
   * Which kitchen is on screen, as chips, plus where you are when that is not
   * home. Nothing shows while there is only one kitchen.
   * @returns {HTMLElement | null}
   */
  function renderKitchenBar() {
    if (state.kitchens.length < 2) {
      return null;
    }
    const bar = el("div", "pantry__kitchens");
    const current = state.kitchens.find((kitchen) => kitchen.is_current);
    if (current && !current.is_home) {
      const where = el("p", "pantry__where");
      where.append(document.createTextNode(`You are at ${current.name}. `));
      const change = document.createElement("a");
      change.href = "#settings";
      change.textContent = "Change";
      where.append(change);
      bar.append(where);
    }
    const chips = el("div", "pantry__kitchen-chips");
    chips.setAttribute("role", "group");
    chips.setAttribute("aria-label", "Kitchen shown");
    for (const kitchen of state.kitchens) {
      const chip = el("button", "pantry__kitchen-chip", kitchen.name);
      chip.setAttribute("type", "button");
      chip.setAttribute("aria-pressed", String(kitchen.id === state.viewingId));
      chip.addEventListener("click", () => void viewKitchen(kitchen.id));
      chips.append(chip);
    }
    bar.append(chips);
    return bar;
  }

  /**
   * @param {PantryItem} item
   * @returns {HTMLLIElement}
   */
  function renderRow(item) {
    const li = document.createElement("li");
    li.className = "pantry__item";
    if (state.flashId !== null && item.id === state.flashId) {
      li.classList.add("pantry__item--flash");
    }
    if (state.editId !== null && item.id === state.editId) {
      li.append(renderEditor(item));
    } else {
      li.append(renderSwipeRow(item));
    }
    return li;
  }

  /**
   * Slide the open row, if any, back into place without a repaint, so a new
   * gesture on another row is not interrupted by a DOM rebuild.
   */
  function closeOpenSwipe() {
    if (state.swipedId === null) {
      return;
    }
    const open = container.querySelector(`[data-swipe-id="${state.swipedId}"]`);
    if (open instanceof HTMLElement) {
      setSwipe(open, 0, false);
    }
    state.swipedId = null;
  }

  /**
   * Place a swipe row's front layer and expose its Remove button only while it
   * shows, so a closed row has one tab stop and one thing to read.
   * @param {HTMLElement} wrap
   * @param {number} offset
   * @param {boolean} dragging
   */
  function setSwipe(wrap, offset, dragging) {
    const front = wrap.querySelector(".pantry__row");
    const remove = wrap.querySelector(".pantry__swipe-remove");
    if (!(front instanceof HTMLElement) || !(remove instanceof HTMLElement)) {
      return;
    }
    wrap.classList.toggle("pantry__swipe--dragging", dragging);
    wrap.classList.toggle("pantry__swipe--right", offset > 0);
    front.style.transform = offset === 0 ? "" : `translateX(${offset}px)`;
    const shown = offset < 0;
    remove.tabIndex = shown ? 0 : -1;
    remove.toggleAttribute("aria-hidden", !shown);
  }

  /**
   * A read row that a touch can slide left: part way shows Remove, all the way
   * removes the item (with Undo, like every removal). Mouse and keyboard keep
   * the row's tap-to-edit and the editor's Remove button.
   * @param {PantryItem} item
   * @returns {HTMLElement}
   */
  function renderSwipeRow(item) {
    const wrap = el("div", "pantry__swipe");
    const row = renderReadRow(item);
    if (item.id === null) {
      wrap.append(row);
      return wrap;
    }
    const id = item.id;
    wrap.dataset.swipeId = String(id);

    const remove = el("button", "pantry__swipe-remove", "Remove");
    remove.setAttribute("type", "button");
    remove.setAttribute("aria-label", `Remove ${item.name}`);
    remove.addEventListener("click", () => removeItem(item));
    // Only a hint while the finger drags right; the editor has the same switch
    // for mouse and keyboard.
    const low = el("span", "pantry__swipe-low", item.running_low ? "In stock" : "Low");
    low.setAttribute("aria-hidden", "true");
    wrap.append(remove, low, row);
    setSwipe(wrap, state.swipedId === id ? -SWIPE_REVEAL_PX : 0, false);

    /** @type {{ x: number, y: number, open: boolean, axis: "x" | "y" | null, offset: number } | null} */
    let gesture = null;
    // A finished swipe still ends in a click on the row; that click must not
    // open the editor.
    let swallowClick = false;

    row.addEventListener("pointerdown", (event) => {
      // A swipe's trailing click does not always arrive; never let it eat
      // the next tap.
      swallowClick = false;
      if (event.pointerType !== "touch") {
        return;
      }
      if (state.swipedId !== id) {
        closeOpenSwipe();
      }
      gesture = {
        x: event.clientX,
        y: event.clientY,
        open: state.swipedId === id,
        axis: null,
        offset: state.swipedId === id ? -SWIPE_REVEAL_PX : 0,
      };
    });
    row.addEventListener("pointermove", (event) => {
      if (gesture === null) {
        return;
      }
      const dx = event.clientX - gesture.x;
      gesture.axis ??= swipeAxis(dx, event.clientY - gesture.y);
      if (gesture.axis !== "x") {
        return;
      }
      if (!row.hasPointerCapture(event.pointerId)) {
        row.setPointerCapture(event.pointerId);
      }
      swallowClick = true;
      gesture.offset = swipeOffset(dx, gesture.open, wrap.clientWidth);
      setSwipe(wrap, gesture.offset, true);
    });
    const finish = () => {
      if (gesture === null) {
        return;
      }
      const { axis, offset, open } = gesture;
      gesture = null;
      if (axis !== "x") {
        // A tap on an open row closes it. Browsers do not reliably send a
        // click for a tap on a slid row, so act here and swallow any click.
        if (open && axis === null) {
          swallowClick = true;
          closeOpenSwipe();
        }
        return;
      }
      const outcome = swipeOutcome(offset, wrap.clientWidth);
      if (outcome === "remove") {
        removeItem(item);
        return;
      }
      if (outcome === "low") {
        setSwipe(wrap, 0, false);
        toggleLow(item);
        return;
      }
      state.swipedId = outcome === "open" ? id : null;
      setSwipe(wrap, outcome === "open" ? -SWIPE_REVEAL_PX : 0, false);
    };
    row.addEventListener("pointerup", finish);
    row.addEventListener("pointercancel", () => {
      gesture = null;
      setSwipe(wrap, state.swipedId === id ? -SWIPE_REVEAL_PX : 0, false);
    });
    row.addEventListener(
      "click",
      (event) => {
        if (swallowClick) {
          swallowClick = false;
          event.stopImmediatePropagation();
          return;
        }
        // A tap on an open row closes it rather than opening the editor.
        if (state.swipedId === id) {
          event.stopImmediatePropagation();
          closeOpenSwipe();
        }
      },
      { capture: true },
    );
    return wrap;
  }

  /**
   * @param {PantryItem} item
   * @returns {HTMLButtonElement}
   */
  function renderReadRow(item) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "pantry__row";
    button.addEventListener("click", () => openEditor(item));

    const main = el("div", "pantry__row-main");
    main.append(el("span", "pantry__name", item.name));
    if (item.quantity) {
      main.append(el("span", "pantry__qty", item.quantity));
    }
    button.append(main);

    if (item.running_low) {
      button.append(el("span", "pantry__badge pantry__badge--low", "Low"));
    }
    const status = expiryStatus(item.expires, today);
    if (status) {
      const badge = el("span", "pantry__badge", status.short);
      badge.classList.add(
        status.kind === "expired" ? "pantry__badge--expired" : "pantry__badge--soon",
      );
      button.append(badge);
    }
    // The other grouping, as a quiet tag: where it lives when grouped by type,
    // what it is when grouped by place.
    button.append(
      el(
        "span",
        "pantry__tag",
        state.groupBy === "type"
          ? locationLabel(item.location)
          : foodGroupShort(item.food_group ?? "unknown"),
      ),
    );
    button.append(chevron());
    return button;
  }

  /**
   * @param {PantryItem} item
   * @returns {HTMLFormElement}
   */
  function renderEditor(item) {
    const form = document.createElement("form");
    form.className = "pantry__editor";
    form.setAttribute("aria-label", `Edit ${item.name}`);
    const draft = state.editDraft;

    const head = el("div", "pantry__editor-head");
    head.append(el("span", "pantry__eyebrow", "Editing"));
    const close = el("button", "pantry__icon-btn");
    close.setAttribute("type", "button");
    close.setAttribute("aria-label", "Close without saving");
    close.textContent = "×";
    close.addEventListener("click", closeEditor);
    head.append(close);
    form.append(head);

    const name = field("Name", "text", draft.name);
    name.input.required = true;
    name.input.addEventListener("input", () => {
      draft.name = name.input.value;
    });
    const quantity = field("Quantity", "text", draft.quantity, "optional, e.g. mezzo barattolo");
    quantity.input.addEventListener("input", () => {
      draft.quantity = quantity.input.value;
    });
    const group = groupSelect("Group", draft.food_group, (value) => {
      draft.food_group = value;
    });
    form.append(name.field, group.field, quantity.field);

    const movedNote = el("p", "pantry__moved-note");
    const refreshMovedNote = () => {
      if (draft.location !== item.location) {
        movedNote.textContent = `Moves from ${locationLabel(item.location)} to ${locationLabel(draft.location)} when you save.`;
        movedNote.hidden = false;
      } else {
        movedNote.hidden = true;
      }
      save.textContent = draft.location !== item.location ? "Save & move" : "Save";
    };
    const seg = segmentedLocation("Where it lives", draft.location, (value) => {
      draft.location = value;
      refreshMovedNote();
    });
    seg.append(movedNote);
    form.append(seg);

    const expires = field("Best before", "date", draft.expires);
    const noteLine = el("p", "pantry__exp-note");
    const refreshExpNote = () => {
      const status = expiryStatus(draft.expires || null, today);
      noteLine.className = "pantry__exp-note";
      if (status?.kind === "expired") {
        noteLine.classList.add("pantry__exp-note--expired");
      } else if (status?.kind === "soon") {
        noteLine.classList.add("pantry__exp-note--soon");
      }
      noteLine.textContent = expiryNote(draft.expires || null, today);
    };
    expires.input.addEventListener("input", () => {
      draft.expires = expires.input.value;
      refreshExpNote();
    });
    const quick = el("div", "pantry__quick");
    quick.setAttribute("role", "group");
    quick.setAttribute("aria-label", "Quick dates");
    for (const [label, offset] of QUICK_DATES) {
      const chip = el("button", "pantry__chip", label);
      chip.setAttribute("type", "button");
      chip.addEventListener("click", () => {
        draft.expires = offset === null ? "" : isoOffset(today, offset);
        expires.input.value = draft.expires;
        refreshExpNote();
      });
      quick.append(chip);
    }
    const dateBlock = el("div", "pantry__date-block");
    dateBlock.append(expires.field, quick, noteLine);
    form.append(dateBlock);

    const lowLabel = el("label", "pantry__low-toggle");
    const lowBox = document.createElement("input");
    lowBox.type = "checkbox";
    lowBox.checked = draft.running_low;
    lowBox.addEventListener("change", () => {
      draft.running_low = lowBox.checked;
    });
    lowLabel.append(lowBox, document.createTextNode("Running low: put it on the shopping list"));
    form.append(lowLabel);

    const actions = el("div", "pantry__editor-actions");
    const remove = el("button", "pantry__remove", "Remove");
    remove.setAttribute("type", "button");
    remove.addEventListener("click", () => removeItem(item));
    const cancel = el("button", "pantry__cancel", "Cancel");
    cancel.setAttribute("type", "button");
    cancel.addEventListener("click", closeEditor);
    const save = el("button", "pantry__save", "Save");
    save.setAttribute("type", "submit");
    actions.append(remove, cancel, save);
    form.append(actions);

    refreshMovedNote();
    refreshExpNote();

    form.addEventListener("submit", (event) => {
      event.preventDefault();
      saveEditor(item);
    });
    return form;
  }

  /**
   * @param {"desktop" | "mobile"} variant
   * @returns {HTMLFormElement}
   */
  function renderAddForm(variant) {
    const draft = state.addDraft;
    const form = document.createElement("form");
    form.className = `pantry__add-form pantry__add-form--${variant}`;
    if (variant === "mobile" && state.addOpen) {
      form.classList.add("pantry__add-form--open");
    }
    form.setAttribute("aria-label", "Add an item");

    const details = el("div", "pantry__add-details");
    if (variant === "desktop") {
      details.append(el("div", "pantry__eyebrow", "Add an item"));
    }

    const submit = el("button", "pantry__save", variant === "desktop" ? "" : "Add");
    submit.setAttribute("type", "submit");
    const seg = segmentedLocation("Where", draft.location, (value) => {
      draft.location = value;
      draft.placeChosen = true;
      if (variant === "desktop") {
        submit.textContent = `Add to ${locationLabel(value)}`;
      }
    });
    const group = groupSelect("Group", draft.food_group, (value) => {
      draft.food_group = value;
      draft.groupChosen = value !== "";
    });

    /** @type {ReturnType<typeof setTimeout> | undefined} */
    let guessTimer;
    /**
     * Prefill the group and the place from the name as it is typed, but never
     * over a choice the person already made.
     * @param {string} name
     */
    const guessFrom = (name) => {
      clearTimeout(guessTimer);
      if (name.trim() === "" || (draft.groupChosen && draft.placeChosen)) {
        return;
      }
      guessTimer = setTimeout(() => {
        void guessPantryItem(name.trim())
          .then((guess) => {
            if (draft.name.trim() !== name.trim()) {
              return;
            }
            if (!draft.groupChosen) {
              draft.food_group = guess.food_group;
              group.select.value = guess.food_group;
            }
            if (!draft.placeChosen) {
              draft.location = guess.location;
              for (const radio of seg.querySelectorAll("input")) {
                radio.checked = radio.value === guess.location;
              }
              if (variant === "desktop") {
                submit.textContent = `Add to ${locationLabel(guess.location)}`;
              }
            }
          })
          .catch(() => {
            // No guess: the server still guesses when the item is saved.
          });
      }, GUESS_DELAY_MS);
    };

    const row = el("div", "pantry__add-row");
    const quantity = field("Quantity", "text", draft.quantity, "optional");
    quantity.input.addEventListener("input", () => {
      draft.quantity = quantity.input.value;
    });
    const expires = field("Best before", "date", draft.expires);
    expires.input.addEventListener("input", () => {
      draft.expires = expires.input.value;
    });
    row.append(quantity.field, expires.field);

    if (variant === "desktop") {
      const nameField = field("Name", "text", draft.name, "e.g. ceci secchi");
      nameField.input.required = true;
      nameField.input.addEventListener("input", () => {
        draft.name = nameField.input.value;
        guessFrom(draft.name);
      });
      submit.classList.add("pantry__save--block");
      submit.textContent = `Add to ${locationLabel(draft.location)}`;
      details.append(nameField.field, group.field, seg, row, submit);
      form.append(details);
      form.addEventListener("submit", (event) => {
        event.preventDefault();
        draft.name = nameField.input.value;
        addDraft(draft);
      });
      return form;
    }

    // mobile: collapsible details above a name + add bar
    details.append(group.field, seg, row);
    const bar = el("div", "pantry__add-bar");
    const nameWrap = el("label", "pantry__add-name");
    nameWrap.append(el("span", "pantry__vh", "Add an item"));
    const nameInput = document.createElement("input");
    nameInput.type = "text";
    nameInput.value = draft.name;
    nameInput.placeholder = "Add an item…";
    nameInput.className = "pantry__input";
    nameInput.addEventListener("input", () => {
      draft.name = nameInput.value;
      guessFrom(draft.name);
    });
    nameInput.addEventListener("focus", () => {
      if (!state.addOpen) {
        state.addOpen = true;
        form.classList.add("pantry__add-form--open");
      }
    });
    nameWrap.append(nameInput);
    bar.append(nameWrap, submit);
    form.append(details, bar);
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      draft.name = nameInput.value;
      addDraft(draft);
    });
    return form;
  }

  /**
   * @param {PantryItem[]} list
   * @param {boolean} expired
   * @returns {HTMLUListElement}
   */
  function renderUseList(list, expired) {
    const ul = document.createElement("ul");
    ul.className = "pantry__use-list";
    for (const item of list) {
      const status = expiryStatus(item.expires, today);
      const li = document.createElement("li");
      li.className = "pantry__use-item";
      const button = el("button", "pantry__use-row");
      button.setAttribute("type", "button");
      button.addEventListener("click", () => openEditor(item));
      button.append(el("span", "pantry__use-name", item.name));
      button.append(el("span", "pantry__use-loc", locationLabel(item.location)));
      const when = el("span", "pantry__use-when", status ? status.long : "");
      if (expired) {
        when.classList.add("pantry__use-when--expired");
      }
      button.append(when);
      li.append(button);
      ul.append(li);
    }
    return ul;
  }

  /**
   * @returns {HTMLElement | null}
   */
  function renderUseSoon() {
    const { soon, expired } = useSoon(state.items, today);
    if (soon.length === 0 && expired.length === 0) {
      return null;
    }
    const section = el("section", "pantry__soon");
    section.setAttribute("aria-label", "Use soon");
    const head = el("div", "pantry__soon-head");
    head.append(el("h2", "pantry__soon-title", "Use soon"));
    head.append(
      el("span", "pantry__eyebrow", soon.length ? `${soon.length} this week` : "nothing pressing"),
    );
    section.append(head);
    if (soon.length) {
      section.append(renderUseList(soon, false));
    }
    if (expired.length) {
      const toggle = el("button", "pantry__exp-toggle");
      toggle.setAttribute("type", "button");
      toggle.setAttribute("aria-expanded", state.expOpen ? "true" : "false");
      const label = `${expired.length} ${expired.length === 1 ? "item is" : "items are"} past the date`;
      toggle.append(el("span", "pantry__exp-toggle-label", label));
      toggle.append(el("span", "pantry__eyebrow", state.expOpen ? "Hide" : "Show"));
      toggle.addEventListener("click", () => {
        state.expOpen = !state.expOpen;
        paint();
      });
      section.append(toggle);
      if (state.expOpen) {
        section.append(renderUseList(expired, true));
      }
    }
    return section;
  }

  /**
   * @returns {HTMLElement}
   */
  function renderEmpty() {
    const section = el("section", "pantry__empty");
    section.setAttribute("aria-label", "Empty pantry");
    section.append(el("div", "pantry__eyebrow", "Nothing stored yet"));
    section.append(
      el("h2", "pantry__empty-title", "An empty shelf is a fine place to start."),
    );
    section.append(
      el(
        "p",
        "pantry__empty-body",
        "Add what is already in your kitchen. Dispensa will then show what you are missing for a recipe and build the shopping list around it.",
      ),
    );
    const chips = el("div", "pantry__staples");
    for (const name of STAPLES) {
      const chip = el("button", "pantry__chip pantry__chip--staple", `+ ${name}`);
      chip.setAttribute("type", "button");
      chip.addEventListener("click", () => addDraft({ ...emptyDraft(), name }));
      chips.append(chip);
    }
    section.append(chips);
    return section;
  }

  /**
   * @returns {HTMLElement}
   */
  /**
   * By type or by place: the same items, grouped two ways.
   * @returns {HTMLElement}
   */
  function renderGroupBy() {
    const group = el("div", "pantry__groupby");
    group.setAttribute("role", "radiogroup");
    group.setAttribute("aria-label", "Group by");
    for (const [value, label] of /** @type {const} */ ([
      ["type", "By type"],
      ["place", "By place"],
    ])) {
      const button = el("button", "pantry__groupby-btn", label);
      button.setAttribute("type", "button");
      button.setAttribute("role", "radio");
      button.setAttribute("aria-checked", String(state.groupBy === value));
      button.addEventListener("click", () => {
        state.groupBy = value;
        saveGroupBy(value);
        paint();
      });
      group.append(button);
    }
    return group;
  }

  /**
   * A group of many small things (spices) as tappable chips; the one being
   * edited opens below the cloud.
   * @param {import("../lib/pantryModel.js").PantrySection} section
   * @returns {HTMLElement}
   */
  function renderChipCloud(section) {
    const card = el("div", "pantry__card pantry__card--chips");
    const cloud = el("div", "pantry__cloud");
    /** @type {PantryItem | null} */
    let editing = null;
    for (const item of section.items) {
      const chip = el("button", "pantry__pill", item.name);
      chip.setAttribute("type", "button");
      chip.setAttribute("aria-label", `Edit ${item.name}`);
      if (expiryStatus(item.expires, today) !== null) {
        chip.classList.add("pantry__pill--soon");
      }
      if (item.running_low) {
        chip.classList.add("pantry__pill--low");
        chip.setAttribute("aria-label", `Edit ${item.name}, running low`);
      }
      if (state.flashId !== null && item.id === state.flashId) {
        chip.classList.add("pantry__pill--flash");
      }
      if (state.editId !== null && item.id === state.editId) {
        chip.setAttribute("aria-expanded", "true");
        editing = item;
      }
      chip.addEventListener("click", () => openEditor(item));
      cloud.append(chip);
    }
    card.append(cloud);
    if (editing) {
      card.append(renderEditor(editing));
    }
    return card;
  }

  function renderList() {
    const column = el("div", "pantry__list");
    const grouped = sections(state.items, today, state.groupBy);
    column.append(renderGroupBy());

    const chips = el("nav", "pantry__jump");
    chips.setAttribute("aria-label", "Jump to section");
    for (const section of grouped) {
      const chip = el("button", "pantry__jump-chip");
      chip.setAttribute("type", "button");
      chip.append(document.createTextNode(section.label));
      chip.append(el("span", "pantry__jump-count", String(section.items.length)));
      chip.addEventListener("click", () => {
        const target = column.querySelector(`[data-sec="${section.key}"]`);
        target?.scrollIntoView({ behavior: "smooth", block: "start" });
      });
      chips.append(chip);
    }
    column.append(chips);

    for (const section of grouped) {
      const block = el("section", "pantry__group");
      block.setAttribute("data-sec", section.key);
      block.setAttribute("aria-label", `${section.label}, ${section.items.length} items`);
      const head = el("div", "pantry__group-head");
      head.append(el("h2", "pantry__group-title", section.label));
      head.append(
        el(
          "span",
          "pantry__eyebrow",
          `${section.items.length} ${section.items.length === 1 ? "item" : "items"}`,
        ),
      );
      if (section.soonCount > 0) {
        head.append(el("span", "pantry__group-note", `${section.soonCount} to use soon`));
      }
      block.append(head);
      if (section.chips) {
        block.append(renderChipCloud(section));
        column.append(block);
        continue;
      }
      const card = el("div", "pantry__card");
      const list = el("ul", "pantry__items");
      for (const item of section.items) {
        list.append(renderRow(item));
      }
      card.append(list);
      block.append(card);
      column.append(block);
    }
    return column;
  }

  function paint() {
    const page = el("div", "pantry");

    const rail = el("div", "pantry__rail");
    const intro = el("div", "pantry__intro");
    intro.append(el("h1", "pantry__title", "Pantry"));
    intro.append(el("p", "pantry__summary", summaryLine(state.items, today)));
    const kitchenBar = renderKitchenBar();
    if (kitchenBar) {
      intro.append(kitchenBar);
    }
    rail.append(intro);
    rail.append(renderAddForm("desktop"));
    const soon = state.items.length > 0 ? renderUseSoon() : null;
    if (soon) {
      rail.append(soon);
    }

    const main = el("div", "pantry__main");
    main.append(rail);
    main.append(state.items.length === 0 ? renderEmpty() : renderList());
    page.append(main);

    if (state.toast) {
      const toast = el("div", "pantry__toast");
      toast.setAttribute("role", "status");
      toast.append(el("span", "pantry__toast-msg", state.toast.message));
      if (state.toast.undo) {
        const undo = el("button", "pantry__toast-undo", "Undo");
        undo.setAttribute("type", "button");
        const action = state.toast.undo;
        undo.addEventListener("click", () => {
          clearTimeout(toastTimer);
          action();
        });
        toast.append(undo);
      }
      page.append(toast);
    }

    page.append(renderAddForm("mobile"));
    container.replaceChildren(page);
  }

  paint();
}

/**
 * @param {string} message
 * @returns {HTMLElement}
 */
function stateMsg(message) {
  return el("p", "state-msg", message);
}
