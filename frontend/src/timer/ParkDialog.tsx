// Parking a task: its name, one word for why, and, for one parked before, what changed.

import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { ChoiceList } from "../activity/ChoiceList";
import { digitHandler, type Choice } from "../activity/keys";
import { ApiError } from "../api/client";
import { parkTask, type Change, type NewPark, type ParkingStatus } from "../api/parking";
import { Dialog } from "../ui/Dialog";
import { duration } from "./format";

const CHANGES: readonly Choice<Change>[] = [
  { value: "split", label: "Split it" },
  { value: "next_action", label: "Defined the next action" },
  { value: "asked_for_help", label: "Asked for help" },
  { value: "rescheduled", label: "Rescheduled it" },
  { value: "dropped", label: "Dropped it" },
];

/** As `name_key` in `miles.timer.parking`, closely enough to offer the question early. */
const key = (name: string) => name.trim().toLowerCase();

interface ParkDialogProps {
  /** Null until it has loaded. The dialog works without it. */
  status: ParkingStatus | null;
  /** The park was stored, or the task dropped. Also after the dialog was closed. */
  onParked: (status: ParkingStatus, dropped: boolean) => void;
  /** A save failed after the dialog was closed. */
  onFailedLate: () => void;
  onClose: () => void;
}

/** Mounted only while open, so each opening starts empty. */
export function ParkDialog({ status, onParked, onFailedLate, onClose }: ParkDialogProps) {
  const id = useId();
  const [name, setName] = useState("");
  const [reason, setReason] = useState("");
  const [change, setChange] = useState<Change | null>(null);
  /** The name the server said it has seen before. */
  const [seen, setSeen] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const sending = useRef(false);
  const open = useRef(true);
  const changes = useRef<HTMLDivElement>(null);
  useEffect(() => {
    open.current = true;
    return () => {
      open.current = false;
    };
  }, []);

  const again =
    key(name) !== "" &&
    (seen === key(name) || (status?.tasks.some((task) => key(task) === key(name)) ?? false));
  const dropping = again && change === "dropped";
  const pickByDigit = digitHandler(CHANGES, setChange);

  const focusChanges = () => changes.current?.querySelector("input")?.focus();
  useEffect(() => {
    if (seen !== null) {
      focusChanges();
    }
  }, [seen]);

  function onKeyDown(event: KeyboardEvent) {
    if (again) {
      pickByDigit(event);
    }
  }

  function save(event: FormEvent) {
    event.preventDefault();
    if (again && change === null) {
      setProblem("Choose what changed.");
      focusChanges();
      return;
    }
    // A park adds debt, so a second Enter must not send a second one.
    if (sending.current) {
      return;
    }
    sending.current = true;
    setProblem(null);
    const park: NewPark = { name, reason };
    if (again && change !== null) {
      park.change = change;
    }
    parkTask(park).then(
      (answer) => {
        onParked(answer, park.change === "dropped");
        if (open.current) {
          onClose();
        }
      },
      (error: unknown) => {
        sending.current = false;
        if (!open.current) {
          onFailedLate();
          return;
        }
        if (error instanceof ApiError && error.code === "park_needs_change") {
          setSeen(key(park.name));
        }
        const told =
          error instanceof ApiError ? (error.errors?.[0]?.msg ?? error.detail) : undefined;
        setProblem(told ?? "The task wasn't parked. Try again.");
      },
    );
  }

  return (
    <Dialog title="Park a task" onClose={onClose}>
      <form className="park-form" autoComplete="off" noValidate onSubmit={save} onKeyDown={onKeyDown}>
        <label className="field">
          Task
          <input
            type="text"
            list={`${id}-tasks`}
            maxLength={200}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        </label>
        <datalist id={`${id}-tasks`}>
          {status?.tasks.map((task) => <option key={task} value={task} />)}
        </datalist>
        {!dropping && (
          <label className="field">
            Why, in one word
            <input
              type="text"
              maxLength={40}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
          </label>
        )}
        {again && (
          <div ref={changes}>
            <ChoiceList label="What changed" options={CHANGES} value={change} onChange={setChange} />
          </div>
        )}
        {status && (
          <p className="park-debt">
            Debt from parking: {duration(status.debt_seconds)}.{" "}
            {dropping
              ? "Dropping adds none."
              : `This park adds ${duration(status.price_seconds)}.`}
          </p>
        )}
        {problem && (
          <p className="dialog-error" role="alert">
            {problem}
          </p>
        )}
        <div className="dialog-actions">
          <button type="submit" className="button button-main">
            {dropping ? "Drop" : "Park"} <kbd className="button-key">Enter</kbd>
          </button>
          <button type="button" className="button" onClick={onClose}>
            Cancel <kbd className="button-key">Esc</kbd>
          </button>
        </div>
      </form>
    </Dialog>
  );
}
