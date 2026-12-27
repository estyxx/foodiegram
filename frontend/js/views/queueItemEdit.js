// @ts-check

import { pasteCaption, reextractQueued } from "../api/client.js";
import { Button } from "../components/Button.js";
import { TextArea } from "../components/Field.js";
import { el } from "../lib/dom.js";

/** @typedef {import("../api/client.js").PendingLink} PendingLink */

const SNIPPET_CHARS = 160;

/**
 * The body of a link that has a caption: a snippet, a link to the recipe once
 * imported, and an editor to change the text (the caption, or your own notes
 * when the recipe is in the comments or on a website) and extract it again now.
 * @param {PendingLink} link
 * @param {(notice?: string) => void} reload
 * @returns {HTMLElement}
 */
export function captionedBody(link, reload) {
  const body = el("div", "queue__captioned");
  const caption = link.caption ?? "";
  const snippet = el(
    "p",
    "queue__snippet",
    caption.length > SNIPPET_CHARS ? `${caption.slice(0, SNIPPET_CHARS)}…` : caption,
  );
  body.append(snippet);

  const row = el("div", "queue__caption-actions");
  if (link.status === "imported") {
    const recipe = el("a", "queue__open", "Open recipe");
    recipe.href = `#recipe/${encodeURIComponent(link.code)}`;
    row.append(recipe);
  }
  // A link inside a running batch waits for the batch, so it is not editable.
  if (link.status !== "extracting") {
    const edit = Button({
      label: "Edit text",
      onClick: () => {
        edit.setAttribute("aria-expanded", "true");
        row.hidden = true;
        body.append(editor(link, reload));
      },
    });
    edit.setAttribute("aria-expanded", "false");
    row.append(edit);
  }
  body.append(row);
  return body;
}

/**
 * @param {PendingLink} link
 * @param {(notice?: string) => void} reload
 * @returns {HTMLElement}
 */
function editor(link, reload) {
  const form = el("form", "queue__caption-form");
  const { element: field, control: area } = TextArea({
    label: `Text to extract ${link.code} from`,
    value: link.caption ?? "",
    rows: 6,
    hideLabel: true,
  });
  const hint = el(
    "p",
    "queue__hint",
    "Change the caption or add your notes, for example the ingredients from the comments.",
  );
  const status = el("p", "queue__hint");
  status.setAttribute("role", "status");

  /** @param {boolean} busy */
  const setBusy = (busy) => {
    for (const control of [extract, save, cancel]) {
      control.disabled = busy;
    }
    area.readOnly = busy;
  };

  const extract = Button({
    label: link.status === "imported" ? "Re-extract now" : "Extract now",
    kind: "primary",
    onClick: () => {
      const text = area.value.trim();
      if (text === "") {
        status.textContent = "Write something to extract from first.";
        return;
      }
      setBusy(true);
      status.textContent = "Extracting… this takes a few seconds.";
      return reextractQueued(link.code, text)
        .then(() => reload(`Extracted ${link.code}. Open the recipe to check it.`))
        .catch(() => {
          setBusy(false);
          status.textContent = "The extraction did not come back. Try again in a moment.";
        });
    },
  });
  const save = Button({
    label: "Save only",
    onClick: () => {
      const text = area.value.trim();
      if (text === "") {
        return;
      }
      setBusy(true);
      return pasteCaption(link.code, text).then(() => reload("Saved."));
    },
  });
  const cancel = Button({ label: "Cancel", kind: "quiet", onClick: () => reload() });
  const actions = el("div", "queue__caption-actions");
  actions.append(extract, save, cancel);
  form.append(hint, field, actions, status);
  return form;
}
