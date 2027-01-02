// The two dialogs for work entered by hand, mounted by the shell so that their actions work on
// every screen, and the line that says what came of them.

import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";

import { addBlock, correctBlock, getBlocks, type Block, type BlockChange, type NewBlock } from "../api/blocks";
import { ApiError } from "../api/client";
import { Button } from "../forms/Button";
import { useKeepValueOnWheel } from "../forms/useKeepValueOnWheel";
import { localToday } from "../localToday";
import { Dialog } from "../ui/Dialog";
import { shortDate } from "../ui/dates";
import { formatHours } from "./Hours";
import { OPEN_ADD_WORK, OPEN_CORRECT_WORK, WORK_CHANGED } from "./manualWork";

/** `MAX_MINUTES` in `miles.timer.manual`. */
const MAX_MINUTES = 1440;
/** `FIRST_DAY` there. */
const FIRST_DAY = "2000-01-01";

const NOT_SAVED = "The block wasn't saved";

/** What the backend said was wrong. Its text is fixed and never holds a sent value. */
function refusal(error: unknown): string {
  if (error instanceof ApiError) {
    const item = error.errors?.find(({ type }) => type === "invalid_block");
    if (item) {
      return item.msg;
    }
    if (error.status === 404) {
      return "That block is no longer there.";
    }
  }
  return "Check what you entered, then try again.";
}

/** A number or time field holding half-typed text reads as empty, which would mean "not given". */
function halfTyped(form: HTMLFormElement): boolean {
  return [...form.querySelectorAll("input")].some((input) => input.validity.badInput);
}

/** Whole minutes from the field, or null when it isn't a whole number of 0 or more. */
function wholeMinutes(text: string): number | null {
  const minutes = Number(text);
  return Number.isInteger(minutes) && minutes >= 0 ? minutes : null;
}

interface FormProps {
  /** Reads the form and gives the write to send, or what is wrong with it. */
  read: (fields: FormData) => (() => Promise<unknown>) | string;
  /** A write ended after or before the dialog closed. */
  onResult: (saved: boolean) => void;
  onClose: () => void;
  children: ReactNode;
}

/** Keeps what was typed when a write is refused, and sends one write at a time. */
function BlockForm({ read, onResult, onClose, children }: FormProps) {
  const [problem, setProblem] = useState("");
  const sending = useRef(false);
  const open = useRef(true);
  useEffect(() => {
    open.current = true;
    return () => {
      open.current = false;
    };
  }, []);

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (sending.current) {
      return;
    }
    const write = halfTyped(event.currentTarget)
      ? "Finish the field that is half typed."
      : read(new FormData(event.currentTarget));
    if (typeof write === "string") {
      setProblem(write);
      return;
    }
    sending.current = true;
    setProblem("");
    write().then(
      () => {
        window.dispatchEvent(new Event(WORK_CHANGED));
        onResult(true);
        if (open.current) {
          onClose();
        }
      },
      (error: unknown) => {
        sending.current = false;
        if (open.current) {
          setProblem(refusal(error));
        } else {
          onResult(false);
        }
      },
    );
  }

  return (
    <form className="dialog-body" autoComplete="off" noValidate onSubmit={save}>
      {children}
      {problem && (
        <p className="dialog-error" role="alert">
          {NOT_SAVED}. {problem}
        </p>
      )}
      <div className="dialog-actions">
        <button type="submit" className="button button-main">
          Save
        </button>
        <Button onClick={onClose}>Cancel</Button>
      </div>
    </form>
  );
}

function Minutes({ name, label, defaultValue }: { name: string; label: string; defaultValue?: number }) {
  const input = useRef<HTMLInputElement>(null);
  useKeepValueOnWheel(input);
  return (
    <label className="field">
      {label}
      <input
        ref={input}
        type="number"
        name={name}
        min={0}
        max={MAX_MINUTES}
        step={1}
        defaultValue={defaultValue}
      />
    </label>
  );
}

function When({ name, label, day, time, today }: {
  name: string;
  label: string;
  day: string;
  time?: string;
  today: string;
}) {
  return (
    <div className="field-row">
      <label className="field">
        {label} day
        <input type="date" name={`${name}_day`} defaultValue={day} min={FIRST_DAY} max={today} />
      </label>
      <label className="field">
        {label} time
        <input type="time" name={`${name}_time`} defaultValue={time} />
      </label>
    </div>
  );
}

type DialogProps = Pick<FormProps, "onResult" | "onClose">;

/** Mounted only while open, so each opening starts empty. */
function AddDialog({ onResult, onClose }: DialogProps) {
  const [today] = useState(localToday);

  function read(fields: FormData) {
    const minutes = wholeMinutes(String(fields.get("minutes")));
    if (!minutes) {
      return "Enter the minutes worked, as a whole number.";
    }
    const off = wholeMinutes(String(fields.get("off")));
    if (off === null) {
      return "The off-task minutes must be a whole number.";
    }
    const block: NewBlock = { minutes };
    if (off) {
      block.off_task_minutes = off;
    }
    const day = String(fields.get("end_day"));
    const time = String(fields.get("end_time"));
    if (time) {
      block.time = time;
    }
    // The day as it was filled in, with no time, means now, also just after midnight.
    if (day && (time || day !== today)) {
      block.day = day;
    }
    return () => addBlock(block);
  }

  return (
    <Dialog title="Add work" onClose={onClose}>
      <BlockForm read={read} onResult={onResult} onClose={onClose}>
        <div className="field-row">
          <Minutes name="minutes" label="Minutes worked" />
          <Minutes name="off" label="Off-task minutes (optional)" />
        </div>
        <When name="end" label="End" day={today} today={today} />
        <p className="manual-note">With no end time, the block ends now.</p>
      </BlockForm>
    </Dialog>
  );
}

const offMinutes = (block: Block) => Math.floor(block.off_task_seconds / 60);

function blockName(block: Block, today: string): string {
  const end =
    block.end_day === block.start_day
      ? block.end_time
      : `${shortDate(block.end_day, today)} ${block.end_time}`;
  const parts = [
    `${shortDate(block.start_day, today)} ${block.start_time} to ${end}`,
    `${formatHours(block.on_task_seconds)} on task`,
  ];
  if (block.by_hand) {
    parts.push("by hand");
  }
  return parts.join(" · ");
}

function CorrectDialog({ onResult, onClose }: DialogProps) {
  const [today] = useState(localToday);
  const [blocks, setBlocks] = useState<Block[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [chosen, setChosen] = useState<number | null>(null);
  const picker = useRef<HTMLSelectElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    getBlocks(controller.signal).then(
      (answer) => {
        if (!controller.signal.aborted) {
          setBlocks(answer.blocks);
        }
      },
      () => {
        if (!controller.signal.aborted) {
          setFailed(true);
        }
      },
    );
    return () => controller.abort();
  }, []);

  const block = blocks?.find(({ id }) => id === chosen) ?? blocks?.[0];
  const ready = block !== undefined;
  // The dialog opened before there was anything but Cancel to focus.
  useEffect(() => {
    if (ready) {
      picker.current?.focus();
    }
  }, [ready]);

  function read(fields: FormData) {
    const shown = block!;
    const change: BlockChange = {};
    for (const name of ["start", "end"] as const) {
      const day = String(fields.get(`${name}_day`));
      const time = String(fields.get(`${name}_time`));
      if (!day || !time) {
        return `Give both the day and the time of the ${name}.`;
      }
      // Only a change is sent, so that an untouched time keeps its seconds.
      if (day !== shown[`${name}_day`] || time !== shown[`${name}_time`]) {
        change[name] = { day, time };
      }
    }
    const off = wholeMinutes(String(fields.get("off")));
    if (off === null) {
      return "The off-task minutes must be a whole number.";
    }
    if (off !== offMinutes(shown)) {
      change.off_task_minutes = off;
    }
    return () => correctBlock(shown.id, change);
  }

  return (
    <Dialog title="Correct a block" onClose={onClose}>
      {!block && (
        <>
          <p className="manual-note" role="status">
            {failed ? "Couldn't load the blocks." : blocks ? "No finished blocks yet." : "Loading…"}
          </p>
          <div className="dialog-actions">
            <Button onClick={onClose}>Cancel</Button>
          </div>
        </>
      )}
      {block && (
        <>
          <label className="field">
            Block
            <select
              ref={picker}
              className="manual-picker"
              value={block.id}
              onChange={(event) => setChosen(Number(event.target.value))}
            >
              {blocks!.map((each) => (
                <option key={each.id} value={each.id}>
                  {blockName(each, today)}
                </option>
              ))}
            </select>
          </label>
          {/* Keyed, so that another block starts from its own values. */}
          <BlockForm key={block.id} read={read} onResult={onResult} onClose={onClose}>
            <When name="start" label="Start" day={block.start_day} time={block.start_time} today={today} />
            <When name="end" label="End" day={block.end_day} time={block.end_time} today={today} />
            <div className="field-row">
              <Minutes name="off" label="Off-task minutes" defaultValue={offMinutes(block)} />
            </div>
          </BlockForm>
        </>
      )}
    </Dialog>
  );
}

export function ManualWork() {
  const [open, setOpen] = useState<"add" | "correct" | null>(null);
  const [message, setMessage] = useState("");

  useEffect(() => {
    const show = (which: "add" | "correct") => () => {
      // A modal dialog has the keyboard.
      if (document.querySelector("dialog[open]")) {
        return;
      }
      setMessage("");
      setOpen(which);
    };
    const add = show("add");
    const correct = show("correct");
    window.addEventListener(OPEN_ADD_WORK, add);
    window.addEventListener(OPEN_CORRECT_WORK, correct);
    return () => {
      window.removeEventListener(OPEN_ADD_WORK, add);
      window.removeEventListener(OPEN_CORRECT_WORK, correct);
    };
  }, []);

  const close = () => setOpen(null);
  const result = (done: string) => (saved: boolean) => setMessage(saved ? done : NOT_SAVED);

  return (
    <>
      <p className="lapse-log-status manual-status" role="status">
        {message}
      </p>
      {open === "add" && <AddDialog onResult={result("Work added")} onClose={close} />}
      {open === "correct" && (
        <CorrectDialog onResult={result("Block corrected")} onClose={close} />
      )}
    </>
  );
}
