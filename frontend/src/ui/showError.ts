import { ApiError, type ApiErrorItem } from "../api/client";

/** Shown for a failure that carries no MILES error body, such as a network failure. */
export const UNKNOWN_ERROR_TEXT = "Something went wrong. Try again.";

export interface ShownError<Field extends string> {
  /** The message of each field the API named. */
  fields: Partial<Record<Field, string>>;
  /** For the status region, or null when every problem is shown under a field. */
  status: string | null;
}

/**
 * What a view shows for a failed call. `fieldLocs` names each field of the form and its path in the
 * request's JSON, e.g. `{ title: ["title"] }`. An error entry that matches no field goes to
 * `status` after the `detail`, so it's never lost.
 */
export function showError<Field extends string = never>(
  error: unknown,
  fieldLocs?: Record<Field, ApiErrorItem["loc"]>,
): ShownError<Field> {
  const fields: Partial<Record<Field, string>> = {};
  // ApiError sets `detail` only together with `code`.
  if (!(error instanceof ApiError) || error.detail === undefined) {
    return { fields, status: UNKNOWN_ERROR_TEXT };
  }

  const known = Object.entries(fieldLocs ?? {}) as [Field, ApiErrorItem["loc"]][];
  const unmatched: string[] = [];
  for (const { loc, msg } of error.errors ?? []) {
    const field = known.find(([, path]) => sameLoc(path, loc))?.[0];
    if (field === undefined) {
      unmatched.push(msg);
    } else {
      const earlier = fields[field];
      fields[field] = earlier === undefined ? msg : `${earlier} ${msg}`;
    }
  }

  const allUnderFields = unmatched.length === 0 && Object.keys(fields).length > 0;
  return { fields, status: allUnderFields ? null : [error.detail, ...unmatched].join(" ") };
}

function sameLoc(left: ApiErrorItem["loc"], right: ApiErrorItem["loc"]): boolean {
  return left.length === right.length && left.every((part, index) => part === right[index]);
}
