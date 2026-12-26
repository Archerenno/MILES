import { useEffect, useRef, type ReactNode } from "react";

import { ApiError } from "../../api/client";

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
