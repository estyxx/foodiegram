// @ts-check

import {
  deleteQueued,
  extractQueue,
  getQueue,
  importQueue,
  lookUpCaption,
  pasteCaption,
} from "../api/client.js";
import { Button } from "../components/Button.js";
import { TextArea } from "../components/Field.js";
import { IconButton } from "../components/IconButton.js";
import { PageHeader } from "../components/PageHeader.js";
import { StateMessage } from "../components/StateMessage.js";
import { el } from "../lib/dom.js";
import { extractPostLinks, summarize } from "../lib/queueLinks.js";
import { addLinks, readWaitingCaptions } from "./queueCapture.js";
import { captionedBody } from "./queueItemEdit.js";

/** @typedef {import("../api/client.js").PendingLink} PendingLink */

const STATUS_LABEL = /** @type {Record<string, string>} */ ({
  new: "Needs caption",
  ready: "Ready",
  extracting: "Extracting…",
  imported: "Imported",
  failed: "Failed",
});

/**
 * What to tell the owner after a caption lookup, by outcome.
 * @type {Record<string, string>}
 */
const LOOKUP_MESSAGE = {
  found: "Caption found. It is ready to extract.",
  no_caption: "This post has no caption. Paste the recipe from the comments or its website.",
  login_wall: "Instagram asked for a login. Paste the caption, or try again later.",
  rate_limited: "Instagram is limiting requests. Paste the caption, or try again later.",
  not_found: "Instagram says this post does not exist or is private.",
  failed: "Could not read the post. Paste the caption, or try again.",
};

/**
 * The message for a lookup outcome, or "" when no lookup ran.
 * @param {string | null | undefined} outcome
 * @returns {string}
 */
export function lookupMessage(outcome) {
  if (!outcome) {
    return "";
  }
  return LOOKUP_MESSAGE[outcome] ?? LOOKUP_MESSAGE.failed;
}

/**
 * @param {PendingLink} link
 * @param {(notice?: string) => void} reload
 * @returns {HTMLElement}
 */
function renderItem(link, reload) {
  const item = el("article", "queue__item");

  const head = el("div", "queue__head");
  const open = document.createElement("a");
  open.className = "queue__link";
  open.href = link.url;
  open.target = "_blank";
  open.rel = "noreferrer";
  open.textContent = link.code;
  const status = el("span", `queue__status queue__status--${link.status}`);
  status.textContent = STATUS_LABEL[link.status] ?? link.status;
  const remove = IconButton({
    glyph: "×",
    name: `Remove ${link.code}`,
    onClick: () => void deleteQueued(link.code).then(() => reload()),
  });
  head.append(open, status, remove);
  item.append(head);

  if (link.caption === null) {
    const form = document.createElement("form");
    form.className = "queue__caption-form";
    const { element: field, control: area } = TextArea({
      label: `Caption for ${link.code}`,
      rows: 3,
      placeholder: "Paste the caption, or the recipe from the comments or a website…",
      hideLabel: true,
    });
    const save = Button({ label: "Save caption", kind: "primary", type: "submit" });
    const find = Button({
      label: "Read it from Instagram",
      onClick: () => {
        find.textContent = "Reading…";
        return lookUpCaption(link.code)
          .then((updated) => reload(lookupMessage(updated.caption_lookup)))
          .catch(() => reload(lookupMessage("failed")));
      },
    });
    const actions = el("div", "queue__caption-actions");
    actions.append(save, find);
    form.append(field, actions);
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      if (area.value.trim() === "") {
        return;
      }
      void pasteCaption(link.code, area.value.trim()).then(() => reload());
    });
    item.append(form);
  } else {
    item.append(captionedBody(link, reload));
  }
  return item;
}

/**
 * The launch/import toolbar: one batch button per actionable queue state.
 * @param {PendingLink[]} links
 * @param {(notice?: string) => void} reload
 * @returns {HTMLElement}
 */
function buildToolbar(links, reload) {
  const ready = links.filter((link) => link.status === "ready").length;
  const extracting = links.filter((link) => link.status === "extracting").length;
  const waiting = links.filter((link) => link.status === "new" && link.caption === null);

  const bar = el("div", "queue__toolbar");
  const status = el("p", "queue__toolbar-status");
  status.setAttribute("role", "status");
  status.setAttribute("aria-live", "polite");

  /**
   * @param {string} label
   * @param {number} n
   * @param {() => Promise<number>} action
   * @param {(n: number) => string} done
   * @returns {HTMLButtonElement}
   */
  const button = (label, n, action, done) => {
    const btn = Button({
      label: n > 0 ? `${label} (${n})` : label,
      kind: "primary",
      onClick: () => {
        status.textContent = "Working…";
        return action()
          .then((count) => {
            status.textContent = done(count);
            reload();
          })
          .catch(() => {
            status.textContent = "That didn't work — check the server and try again.";
          });
      },
    });
    btn.disabled = n === 0;
    return btn;
  };

  const read = Button({
    label: waiting.length > 0 ? `Read captions (${waiting.length})` : "Read captions",
    onClick: () => {
      for (const control of bar.querySelectorAll("button")) {
        control.disabled = true;
      }
      return readWaitingCaptions(waiting, (done, total) => {
        status.textContent = `Reading caption ${done} of ${total}…`;
      }).then((tally) => reload(summarize(tally)));
    },
  });
  read.disabled = waiting.length === 0;

  bar.append(
    read,
    button(
      "Launch extraction",
      ready,
      extractQueue,
      (n) => `Submitted ${n} for extraction.`,
    ),
    button(
      "Import finished",
      extracting,
      importQueue,
      (n) => (n > 0 ? `Imported ${n} recipe${n === 1 ? "" : "s"}.` : "Nothing ready yet."),
    ),
    status,
  );
  return bar;
}

/**
 * Render the capture queue (#queue).
 * @param {HTMLElement} container
 * @param {string} [notice] a message from the last action, shown under the form
 */
export async function renderQueue(container, notice = "") {
  const page = el("div", "queue page--narrow");

  const addForm = document.createElement("form");
  addForm.className = "queue__add";
  const { element: urlsField, control: urls } = TextArea({
    label: "Instagram links, one or more",
    rows: 2,
    placeholder: "Paste one or more Instagram links…",
    hideLabel: true,
  });
  const add = Button({ label: "Add", kind: "primary", type: "submit" });
  addForm.append(urlsField, add);

  const body = el("div", "queue__body");
  /** @param {string} [message] */
  const reload = (message) => {
    void renderQueue(container, message);
  };
  const status = el("p", "queue__notice");
  status.setAttribute("role", "status");
  status.textContent = notice;
  urls.addEventListener("input", () => urls.setCustomValidity(""));
  addForm.addEventListener("submit", (event) => {
    event.preventDefault();
    const found = extractPostLinks(urls.value);
    if (found.length === 0) {
      urls.setCustomValidity("Paste at least one Instagram post or reel link.");
      urls.reportValidity();
      return;
    }
    // Each caption waits on Instagram, so a long list takes a while: keep the
    // page open until the summary appears.
    add.disabled = true;
    add.textContent = "Adding…";
    void addLinks(found, (done, total) => {
      status.textContent =
        total === 1
          ? "Adding the link and reading its caption…"
          : `Adding ${done} of ${total} and reading captions… keep this page open.`;
    }).then((tally) => reload(summarize(tally)));
  });

  page.append(PageHeader({ title: "Queue" }), addForm, status, body);
  container.replaceChildren(page);

  /** @type {PendingLink[]} */
  let links;
  try {
    links = await getQueue();
  } catch {
    body.append(StateMessage("Could not load the queue."));
    return;
  }

  if (links.length === 0) {
    body.append(
      StateMessage(
        "Nothing queued. Paste Instagram links above, as many as you like: their captions are read for you when Instagram allows it.",
      ),
    );
    return;
  }

  body.append(buildToolbar(links, reload));
  for (const link of links) {
    body.append(renderItem(link, reload));
  }
}
