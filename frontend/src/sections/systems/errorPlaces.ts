import type { ApiErrorItem } from "../../api/client";

/** The key of one control on an editor, from a path into the request's JSON. */
export const fieldKey = (...path: (string | number)[]): string => JSON.stringify(path);

/**
 * The messages of a 422 by control key. A position in a list is replaced with the id of the item
 * there in `body`, the request as it was sent, so a message stays with its row when rows move.
 */
export function errorsByKey(
  errors: readonly ApiErrorItem[],
  body: unknown,
): Record<string, string> {
  const result: Record<string, string> = {};
  for (const { loc, msg } of errors) {
    let value = body;
    const path = loc.map((part) => {
      value = (value as Record<string | number, unknown> | undefined)?.[part];
      const id = (value as { id?: unknown } | undefined)?.id;
      return typeof part === "number" && typeof id === "string" ? id : part;
    });
    const key = fieldKey(...path);
    result[key] = result[key] === undefined ? msg : `${result[key]} ${msg}`;
  }
  return result;
}
