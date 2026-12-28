import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { Link } from "react-router";

import { ApiError } from "../../api/client";
import { getSystem, type Primitive, type System } from "../../api/systems";
import { Button } from "../../forms/Button";

export const ACTIVE_HELP =
  "The active time system is the one you're working under now. It's separate from the system document MILES answers from.";

/** The page's heading, which takes focus when the page opens. */
export function PageHeading({ children }: { children: ReactNode }) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus(), []);
  return (
    <h1 ref={heading} tabIndex={-1}>
      {children}
    </h1>
  );
}

/** What to say after a change failed. */
export function writeFailure(error: unknown): string {
  if (!(error instanceof ApiError)) {
    return "Couldn't reach MILES. The change may not have been saved.";
  }
  return error.detail ?? `The change may not have been saved (status ${error.status}).`;
}

/** What to say after a load failed. */
export function loadFailure(error: unknown): string {
  if (!(error instanceof ApiError)) {
    return "Couldn't reach MILES.";
  }
  return error.detail ?? `Couldn't load this (status ${error.status}).`;
}

export interface FormErrors {
  name?: string;
  description?: string;
  /** Messages that match no field on the form. */
  others: string[];
}

export const NO_ERRORS: FormErrors = { others: [] };

/** A 422's messages by field, or null when the error names none. */
export function formErrors(
  error: unknown,
  fields: readonly ("name" | "description")[],
): FormErrors | null {
  if (!(error instanceof ApiError) || error.status !== 422 || !error.errors?.length) {
    return null;
  }
  const result: FormErrors = { others: [] };
  for (const { loc, msg } of error.errors) {
    const field = loc.length === 1 ? fields.find((name) => name === loc[0]) : undefined;
    if (field === undefined) {
      result.others.push(msg);
    } else {
      result[field] = result[field] === undefined ? msg : `${result[field]} ${msg}`;
    }
  }
  return result;
}

export interface Detail {
  system: System;
  subSystems: System[];
  /** Null for a top-level system. */
  parent: System | null;
  primitives: Primitive[];
}

export async function loadDetail(id: number, signal?: AbortSignal): Promise<Detail> {
  const { system, sub_systems, primitives } = await getSystem(id, false, signal);
  const parent =
    system.parent_id === null ? null : (await getSystem(system.parent_id, false, signal)).system;
  return { system, subSystems: sub_systems, parent, primitives };
}

/** An archived system, or one under an archived parent, can't be changed. */
export function isReadOnly({ system, parent }: Pick<Detail, "system" | "parent">): boolean {
  return system.archived_at !== null || (parent !== null && parent.archived_at !== null);
}

/** An id from the address, or null when it can't be one. */
export function readId(text: string): number | null {
  return /^[1-9]\d{0,14}$/.test(text) ? Number(text) : null;
}

export function Missing({ what }: { what: "system" | "primitive" }) {
  return (
    <div className="card systems">
      <PageHeading>{what === "system" ? "System" : "Primitive"} not found</PageHeading>
      <p>There is no {what} at this address.</p>
      <Link className="system-link" to="/systems">
        All systems
      </Link>
    </div>
  );
}

/** A held Enter must not work the button that focus has just moved to. */
function ignoreRepeat(event: KeyboardEvent) {
  if (event.repeat && event.key === "Enter") {
    event.preventDefault();
  }
}

/**
 * Archive, asked once in place, or unarchive. `onChange` resolves when the change has been
 * answered, whether it worked or not, and focus then goes to the button that is there.
 */
export function ArchiveControls({
  archived,
  onChange,
}: {
  archived: boolean;
  onChange: (archive: boolean) => Promise<void>;
}) {
  const [confirming, setConfirming] = useState(false);
  /** Set to move focus once the buttons have changed. */
  const [focusOn, setFocusOn] = useState<{ button: "cancel" | "archive" } | null>(null);
  const sending = useRef(false);
  const archiveButton = useRef<HTMLButtonElement>(null);
  const cancelButton = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (focusOn !== null) {
      (focusOn.button === "cancel" ? cancelButton : archiveButton).current?.focus();
    }
  }, [focusOn]);

  async function change(archive: boolean) {
    if (sending.current) {
      return;
    }
    sending.current = true;
    try {
      await onChange(archive);
    } finally {
      sending.current = false;
      setConfirming(false);
      setFocusOn({ button: "archive" });
    }
  }

  function confirmArchive(asking: boolean) {
    setConfirming(asking);
    setFocusOn({ button: asking ? "cancel" : "archive" });
  }

  return (
    <div className="system-part system-actions" onKeyDown={ignoreRepeat}>
      {/* Keyed, so that one button's node, with focus, never turns into another. */}
      {archived ? (
        <Button key="unarchive" ref={archiveButton} onClick={() => void change(false)}>
          Unarchive
        </Button>
      ) : confirming ? (
        <>
          <Button key="confirm" onClick={() => void change(true)}>
            Confirm archive
          </Button>
          <Button key="cancel" ref={cancelButton} onClick={() => confirmArchive(false)}>
            Cancel
          </Button>
        </>
      ) : (
        <Button key="archive" ref={archiveButton} onClick={() => confirmArchive(true)}>
          Archive
        </Button>
      )}
    </div>
  );
}
