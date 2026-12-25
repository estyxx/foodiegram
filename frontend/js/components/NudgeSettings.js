// @ts-check

import {
  changeNudgeHours,
  getNudges,
  turnOffNudges,
  turnOnNudges,
} from "../api/client.js";
import { el } from "../lib/dom.js";
import { hourLabel } from "../lib/exerciseCard.js";
import { askPermission, canPush, pushSubscription } from "../lib/push.js";
import { Button } from "./Button.js";

/** @typedef {import("../api/client.js").Nudges} Nudges */

const SAVE_FAILED = "Couldn't save that. Check the connection and try again.";
const LAST_HOUR = 24;

/**
 * Turn the surprise nudges on for this phone, choose their hours, or stop them.
 * @param {Nudges} initial
 * @returns {HTMLElement}
 */
export function NudgeSettings(initial) {
  let nudges = initial;
  const section = el("section", "nudges");
  section.setAttribute("aria-labelledby", "nudges-title");
  const title = el("h2", "nudges__title", "Surprise nudges");
  title.id = "nudges-title";
  const body = el("div", "nudges__body");
  const status = el("p", "nudges__status");
  status.setAttribute("role", "status");
  section.append(title, body, status);

  /**
   * Run a change, then show how things stand now.
   * @param {() => Promise<string>} change resolves with what to announce
   */
  async function apply(change) {
    try {
      status.textContent = await change();
    } catch {
      status.textContent = SAVE_FAILED;
    }
    paint();
  }

  async function turnOn() {
    if (!canPush()) {
      status.textContent =
        "This browser can't get nudges. On iPhone, add Dispensa to the Home Screen and open it from there.";
      return;
    }
    // Before any await: iOS only shows the prompt inside the tap.
    askPermission();
    await apply(async () => {
      const subscription = await pushSubscription();
      if (subscription === null) {
        return Notification.permission === "granted"
          ? "The server isn't set up to send notifications yet."
          : "Notifications are blocked. Allow them for Dispensa in your phone's settings.";
      }
      const { timeZone } = Intl.DateTimeFormat().resolvedOptions();
      nudges = await turnOnNudges(subscription, timeZone);
      return "Nudges are on for this device.";
    });
  }

  async function turnOff() {
    await apply(async () => {
      await turnOffNudges();
      nudges = await getNudges();
      return "Nudges are off.";
    });
  }

  /**
   * @param {string} text
   * @param {number} value
   * @param {{ from: number, to: number }} range
   * @param {(hour: number) => [number, number]} hoursFor the new hours for a choice
   * @returns {HTMLElement}
   */
  function hourSelect(text, value, { from, to }, hoursFor) {
    const label = el("label", "nudges__field", text);
    const select = el("select", "nudges__select");
    for (let hour = from; hour <= to; hour += 1) {
      const option = el("option", "", hourLabel(hour));
      option.value = String(hour);
      option.selected = hour === value;
      select.append(option);
    }
    select.addEventListener("change", () => {
      const [first, last] = hoursFor(Number(select.value));
      void apply(async () => {
        nudges = await changeNudgeHours(first, last);
        return "Hours saved.";
      });
    });
    label.append(select);
    return label;
  }

  function paint() {
    const { first_hour: first, last_hour: last, per_day: perDay } = nudges;
    const span = `between ${hourLabel(first)} and ${hourLabel(last)}`;
    if (!nudges.on) {
      body.replaceChildren(
        el(
          "p",
          "nudges__hint",
          `${perDay} times a day, at random moments ${span}, your phone offers one tiny exercise.`,
        ),
        Button({ label: "Turn on nudges", onClick: turnOn }),
      );
      return;
    }
    const hours = el("div", "nudges__hours");
    // Each nudge needs an hour of room, so the two ends keep their distance.
    hours.append(
      hourSelect("From", first, { from: 0, to: LAST_HOUR - perDay }, (hour) => [
        hour,
        Math.max(last, hour + perDay),
      ]),
      hourSelect("Until", last, { from: first + perDay, to: LAST_HOUR }, (hour) => [
        first,
        hour,
      ]),
    );
    body.replaceChildren(
      el("p", "nudges__hint", `On: ${perDay} random moments a day.`),
      hours,
      Button({ label: "Turn off", kind: "quiet", onClick: turnOff }),
    );
  }

  paint();
  return section;
}
