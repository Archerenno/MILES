import { openLapseLog } from "../activity/openLapseLog";
import { CALENDAR_CONTROLS, runCalendarAction } from "../calendar/actions";
import type { Section } from "../sections/registry";
import { closeTimerWarning, sendTimerCommand } from "../timer/commands";
import { openPark } from "../timer/parkingEvents";
import type { Shortcut } from "./shortcuts";

/** What an action's `run` can use. */
export interface ActionContext {
  navigate: (path: string) => void;
  openPalette: () => void;
  openHelp: () => void;
}

export interface Action {
  /** Unique key. */
  id: string;
  /** Shown in the palette and the shortcut help. */
  label: string;
  run: (context: ActionContext) => void;
  /** More words the palette matches. */
  keywords?: readonly string[];
  shortcut?: Shortcut;
  /** A section's id. The action then exists only while that section is open. */
  section?: string;
}

export const OPEN_PALETTE = "open-palette";

// The single source for the palette, the shortcuts and the shortcut help: add an action by adding
// an entry. "Go to" actions are made from the section registry, so don't add those here.
export const actions: readonly Action[] = [
  {
    id: "log-lapse",
    label: "Log a lapse",
    keywords: ["slip"],
    shortcut: { key: "l" },
    run: () => openLapseLog(),
  },
  {
    id: "timer-start",
    label: "Start or resume the timer",
    keywords: ["focus", "work"],
    shortcut: { key: "s", alt: true },
    run: () => sendTimerCommand("start"),
  },
  {
    id: "timer-need",
    label: "Pause the timer for a need",
    keywords: ["focus", "break"],
    shortcut: { key: "n", alt: true },
    run: () => sendTimerCommand("need"),
  },
  {
    id: "timer-off-task",
    label: "Pause the timer off task",
    keywords: ["focus", "break"],
    shortcut: { key: "o", alt: true },
    run: () => sendTimerCommand("off_task"),
  },
  {
    id: "timer-stop",
    label: "Stop the timer",
    keywords: ["focus", "end"],
    shortcut: { key: "x", alt: true },
    run: () => sendTimerCommand("stop"),
  },
  {
    id: "park-task",
    label: "Park a task",
    keywords: ["stuck", "switch", "drop"],
    shortcut: { key: "p", alt: true },
    run: () => openPark(),
  },
  {
    id: "flow-block",
    label: "Start a flow block",
    keywords: ["focus", "work", "deep"],
    shortcut: { key: "b", alt: true },
    run: () => sendTimerCommand("flow"),
  },
  {
    id: "timer-warning-close",
    label: "Close the timer warning",
    keywords: ["focus", "dismiss"],
    shortcut: { key: "w", alt: true },
    run: () => closeTimerWarning(),
  },
  {
    id: OPEN_PALETTE,
    label: "Open the command palette",
    shortcut: { key: "k", ctrl: true },
    run: (context) => context.openPalette(),
  },
  {
    id: "show-shortcuts",
    label: "Show keyboard shortcuts",
    keywords: ["help"],
    shortcut: { key: "?" },
    run: (context) => context.openHelp(),
  },
  ...CALENDAR_CONTROLS.map(
    ({ action, actionLabel, key }): Action => ({
      id: `calendar-${action}`,
      label: actionLabel,
      shortcut: { key },
      section: "calendar",
      run: () => runCalendarAction(action),
    }),
  ),
];

/** Every action: one "Go to" for each section, then `others`. */
export function allActions(sections: readonly Section[], others: readonly Action[]): Action[] {
  const goTo = sections.map(
    ({ id, label, path, shortcut }): Action => ({
      id: `go-to-${id}`,
      label: `Go to ${label}`,
      shortcut,
      run: (context) => context.navigate(path),
    }),
  );
  return [...goTo, ...others];
}

/** The actions that exist on the screen of the section `sectionId` (undefined on the not-found page). */
export function actionsFor(all: readonly Action[], sectionId: string | undefined): Action[] {
  return all.filter(({ section }) => section === undefined || section === sectionId);
}
