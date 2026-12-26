import type { ComponentType } from "react";

import type { Definition } from "../../../api/systems";

/**
 * Spread onto the form part that edits `path`, a path into the definition. It puts the server's
 * message beside that part. An item in a list is named by its id, never its position:
 * `field("items", item.id, "label")`.
 */
export type FieldProps = (...path: string[]) => { "data-loc": string; error: string | undefined };

export interface EditorProps<D extends Definition> {
  definition: D;
  /** Must be called in the same event as the change, not after a request. */
  onChange: (definition: D) => void;
  field: FieldProps;
}

/** What one kind adds: a file holding this, and an entry in `registry.ts`. */
export interface KindEditor<D extends Definition> {
  /** The kind's name in the UI. */
  label: string;
  emptyDefinition: () => D;
  /** One line about a definition, for the system page. */
  summary: (definition: D) => string;
  Editor: ComponentType<EditorProps<D>>;
}

/** A new item's id. It's never shown or edited. */
export const newItemId = (): string => crypto.randomUUID().replaceAll("-", "");
