// @ts-check

import { getCalorieDay } from "../api/client.js";
import { CalorieSummary } from "../components/CalorieSummary.js";
import { FoodList } from "../components/FoodList.js";
import { PageHeader } from "../components/PageHeader.js";
import { StateMessage } from "../components/StateMessage.js";
import { WeekStepper } from "../components/WeekStepper.js";
import { el } from "../lib/dom.js";
import { formatDayLabel } from "../lib/format.js";
import { addDays, isoDate } from "../lib/week.js";

/**
 * Render what was eaten on a day (#calories). Food is logged by telling Claude,
 * so the page only reads, and reads again when you come back to the app.
 * @param {HTMLElement} container
 */
export async function renderCalories(container) {
  let day = isoDate(new Date());
  const page = el("div", "calories page--narrow");
  const content = el("div", "calories__day");
  const stepper = WeekStepper({
    unit: "day",
    onPrevious: () => void show(addDays(day, -1)),
    onNext: () => void show(addDays(day, 1)),
  });
  page.append(
    PageHeader({ title: "Calories", actions: [stepper.element] }),
    content,
  );
  container.replaceChildren(page);

  /** @param {string} wanted ISO date */
  async function show(wanted) {
    day = wanted;
    const today = isoDate(new Date());
    stepper.setRange(day === today ? "Today" : formatDayLabel(day));
    stepper.next.disabled = day >= today;
    try {
      const eaten = await getCalorieDay(wanted);
      // A slow answer for a day already left must not replace the one showing.
      if (wanted !== day) {
        return;
      }
      if (eaten.entries.length > 0) {
        content.replaceChildren(
          CalorieSummary(eaten),
          FoodList(eaten.entries),
          StateMessage("≈ marks an estimate.", "note"),
        );
        return;
      }
      const empty = StateMessage(
        "Nothing logged. Tell Claude what you ate, like “two eggs on toast for breakfast”.",
      );
      // A past day nobody wrote down is unknown, not zero, so it shows no total.
      content.replaceChildren(...(day === today ? [CalorieSummary(eaten), empty] : [empty]));
    } catch {
      if (wanted === day) {
        content.replaceChildren(
          StateMessage("Couldn't load this day. Check the connection.", "error"),
        );
      }
    }
  }

  function refresh() {
    if (!page.isConnected) {
      document.removeEventListener("visibilitychange", refresh);
    } else if (document.visibilityState === "visible") {
      void show(day);
    }
  }
  document.addEventListener("visibilitychange", refresh);
  await show(day);
}
