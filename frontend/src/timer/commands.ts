// The timer's four commands, as sent by the action registry to the readout.

/** The window event that carries a command in its `detail`. */
export const TIMER_COMMAND = "miles:timer-command";

export type TimerCommand = "start" | "need" | "off_task" | "stop";

/** Asks the timer for `command`. The readout decides what it means in the timer's state. */
export function sendTimerCommand(command: TimerCommand): void {
  window.dispatchEvent(new CustomEvent<TimerCommand>(TIMER_COMMAND, { detail: command }));
}
