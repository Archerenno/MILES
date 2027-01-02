// The timer's commands, as sent by the action registry to the readout.

/** The window event that carries a command in its `detail`. */
export const TIMER_COMMAND = "miles:timer-command";

export type TimerCommand = "start" | "need" | "off_task" | "stop" | "flow";

/** Asks the timer for `command`. The readout decides what it means in the timer's state. */
export function sendTimerCommand(command: TimerCommand): void {
  window.dispatchEvent(new CustomEvent<TimerCommand>(TIMER_COMMAND, { detail: command }));
}

/** The window event that closes the warning about a run near its limit. */
export const CLOSE_TIMER_WARNING = "miles:close-timer-warning";

export function closeTimerWarning(): void {
  window.dispatchEvent(new Event(CLOSE_TIMER_WARNING));
}
