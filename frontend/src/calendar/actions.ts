export type CalendarAction = "day" | "week" | "previous" | "today" | "next" | "refresh";

/** Calendar's buttons, in order. The action registry reads the keys from here too. */
export const CALENDAR_CONTROLS: readonly {
  action: CalendarAction;
  /** The button's text. */
  label: string;
  /** What the palette and the shortcut help call it. */
  actionLabel: string;
  key: string;
}[] = [
  { action: "day", label: "Day", actionLabel: "Show the day", key: "d" },
  { action: "week", label: "Week", actionLabel: "Show the week", key: "w" },
  {
    action: "previous",
    label: "Previous",
    actionLabel: "Show the previous day or week",
    key: "p",
  },
  { action: "today", label: "Today", actionLabel: "Show today", key: "t" },
  { action: "next", label: "Next", actionLabel: "Show the next day or week", key: "n" },
  { action: "refresh", label: "Refresh", actionLabel: "Refresh the calendar", key: "r" },
];

/** The window event that asks the Calendar section to act. Its detail is the action. */
export const CALENDAR_ACTION = "miles:calendar-action";

/** Asks the Calendar section to do what its button does. Nothing happens while it isn't shown. */
export function runCalendarAction(action: CalendarAction): void {
  window.dispatchEvent(new CustomEvent(CALENDAR_ACTION, { detail: action }));
}
