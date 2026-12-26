import type { Definition, Kind } from "../../../api/systems";
import { rotationEditor } from "./rotation";
import type { KindEditor } from "./types";

type Editors = { [K in Kind]: KindEditor<Extract<Definition, { kind: K }>> };

// Add a kind's editor by adding an entry.
export const editors: Editors = {
  rotation: rotationEditor,
};

/** The editor of a kind taken from data or the address, or undefined when there is none. */
export function editorFor(kind: string): KindEditor<Definition> | undefined {
  return Object.hasOwn(editors, kind) ? editors[kind as Kind] : undefined;
}
