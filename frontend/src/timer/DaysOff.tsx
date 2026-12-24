import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from "react";

import { getDaysOff, markDays, unmarkDays, type DaysOffAnswer } from "../api/daysOff";
import { parseDate } from "../calendar/dates";
import { Button } from "../forms/Button";
import { localToday } from "../localToday";
import { isTooLong, joinDays, MAX_DAYS, rangeName, splitRange, type DayRange } from "./dayRanges";
import { useReloaded } from "./useReloaded";

const loadDaysOff = (signal: AbortSignal) => getDaysOff(localToday(), signal);

/** The years the server takes. */
const FIRST_DAY = "1900-01-01";
const LAST_DAY = "3000-01-01";

interface Problem {
  field: "start" | "end";
  text: string;
}

/** The range in the two fields, or what is wrong with it. An empty end means the start. */
function readRange(start: HTMLInputElement, end: HTMLInputElement): DayRange | Problem {
  for (const [field, input] of [
    ["start", start],
    ["end", end],
  ] as const) {
    // A half-typed date reads as empty, so `badInput` tells it from an emptied field.
    const day = input.validity.badInput ? null : input.value || (field === "end" ? start.value : "");
    if (day === null || parseDate(day) === null) {
      return { field, text: `Enter a full ${field} day.` };
    }
    if (day < FIRST_DAY || day > LAST_DAY) {
      return { field, text: `The ${field} day must be from 1900 to 3000.` };
    }
  }
  const range = { start: start.value, end: end.value || start.value };
  if (range.end < range.start) {
    return { field: "end", text: "The end day is before the start day." };
  }
  if (isTooLong(range)) {
    return { field: "end", text: `A range can be at most ${MAX_DAYS} days.` };
  }
  return range;
}

/** A held key would act again on whatever has the focus next. */
function ignoreHeldEnter(event: KeyboardEvent) {
  if (event.key === "Enter" && event.repeat) {
    event.preventDefault();
  }
}

/** Marking days off, and the marked days from today onwards. */
export function DaysOff({ onChange }: { onChange: () => void }) {
  const id = useId();
  const { value, failed, reload, replace } = useReloaded(loadDaysOff);
  const startField = useRef<HTMLInputElement>(null);
  const endField = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const changed = useRef({ start: false, end: false });
  const sending = useRef(false);
  const focusAfter = useRef<{ place: number; from: Element | null } | null>(null);
  const [today] = useState(localToday);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [done, setDone] = useState("");
  const [notSaved, setNotSaved] = useState("");

  const days = value?.days.filter((day) => day >= localToday()) ?? [];
  const ranges = joinDays(days);

  // A start day nobody has chosen stays today, past midnight too.
  const followToday = useCallback(() => {
    const start = startField.current;
    const end = endField.current;
    const now = localToday();
    if (start && end && !changed.current.start && start.value !== now) {
      // An end that was the start day moves with it.
      if (end.value === start.value) {
        end.value = now;
      }
      start.value = now;
    }
  }, []);

  useEffect(() => {
    const wanted = focusAfter.current;
    if (wanted === null) {
      return;
    }
    focusAfter.current = null;
    // Not if the owner has moved on while it was being removed.
    if (document.activeElement !== wanted.from && document.activeElement !== document.body) {
      return;
    }
    const buttons = list.current?.querySelectorAll("button") ?? [];
    (buttons[Math.min(wanted.place, buttons.length - 1)] ?? startField.current)?.focus();
  }, [value]);

  /** One write at a time. */
  async function send(write: () => Promise<DaysOffAnswer>, success: string, failure: string) {
    sending.current = true;
    setDone("");
    setNotSaved("");
    try {
      replace(await write());
      setDone(success);
      // The next start day brings the end with it again.
      changed.current.end = false;
    } catch {
      setNotSaved(failure);
      // Some of it may have been stored.
      reload();
    } finally {
      sending.current = false;
      onChange();
    }
  }

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const start = startField.current;
    const end = endField.current;
    if (!start || !end || sending.current) {
      return;
    }
    followToday();
    const range = readRange(start, end);
    if ("text" in range) {
      setProblem(range);
      setDone("");
      setNotSaved("");
      return;
    }
    setProblem(null);
    const button = (event.nativeEvent as SubmitEvent).submitter;
    const unmark = button?.getAttribute("value") === "unmark";
    void send(
      () => (unmark ? unmarkDays : markDays)(range.start, range.end),
      `${unmark ? "Unmarked" : "Marked"} ${rangeName(range)}.`,
      `Couldn't ${unmark ? "unmark" : "mark"} those days. Try again.`,
    );
  }

  function remove(range: DayRange, place: number) {
    if (sending.current) {
      return;
    }
    setProblem(null);
    const from = document.activeElement;
    void send(
      async () => {
        let answer: DaysOffAnswer = { days };
        try {
          for (const piece of splitRange(range)) {
            answer = await unmarkDays(piece.start, piece.end);
          }
          return answer;
        } finally {
          // Only now, so that a load arriving meanwhile doesn't use it up.
          focusAfter.current = { place, from };
        }
      },
      `Removed ${rangeName(range)}.`,
      "Couldn't remove those days. Try again.",
    );
  }

  const describedBy = (field: Problem["field"]) =>
    problem?.field === field
      ? { "aria-invalid": true, "aria-describedby": `${id}-problem` }
      : {};

  return (
    <section className="card days-off" aria-labelledby={`${id}-title`}>
      <h2 id={`${id}-title`} className="tile-label">
        Days off
      </h2>
      <form
        noValidate
        autoComplete="off"
        onSubmit={save}
        onFocus={followToday}
        onKeyDown={ignoreHeldEnter}
      >
        <div className="field-row">
          <label className="field">
            Start day
            <input
              ref={startField}
              type="date"
              defaultValue={today}
              min={FIRST_DAY}
              max={LAST_DAY}
              {...describedBy("start")}
              onChange={(event) => {
                changed.current.start = true;
                setProblem(null);
                if (!changed.current.end && endField.current) {
                  endField.current.value = event.target.value;
                }
              }}
            />
          </label>
          <label className="field">
            End day
            <input
              ref={endField}
              type="date"
              defaultValue={today}
              min={FIRST_DAY}
              max={LAST_DAY}
              {...describedBy("end")}
              onChange={(event) => {
                changed.current.end = event.target.value !== "";
                setProblem(null);
              }}
            />
          </label>
          {/* Wrapped, so that they line up with the bottom of the fields. */}
          <div className="field-row">
            {/* The first submit button is the one Enter presses. */}
            <Button type="submit" variant="main" size="small">
              Mark
            </Button>
            <Button type="submit" value="unmark" size="small">
              Unmark
            </Button>
          </div>
        </div>
        {problem && (
          <p id={`${id}-problem`} className="dialog-error" role="alert">
            {problem.text}
          </p>
        )}
      </form>
      {/* Stays mounted, so that a screen reader hears each message. */}
      <p className="days-off-status" role="status">
        {notSaved || done}
      </p>
      {failed && (
        <p role="status">
          {value ? "Couldn't refresh the days off." : "Couldn't load days off."}
        </p>
      )}
      {!value && !failed && <p>Loading…</p>}
      {value && ranges.length === 0 && <p>No days off from today.</p>}
      <ul ref={list} className="rows" aria-label="Marked days off">
        {ranges.map((range, place) => (
          <li key={range.start} className="row">
            <span>{rangeName(range)}</span>
            <Button
              size="small"
              aria-label={`Remove ${rangeName(range)}`}
              onKeyDown={ignoreHeldEnter}
              onClick={() => remove(range, place)}
            >
              Remove
            </Button>
          </li>
        ))}
      </ul>
    </section>
  );
}
