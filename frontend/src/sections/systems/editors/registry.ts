import type { Definition, Kind } from "../../../api/systems";
import { rotationEditor } from "./rotation";
import type { KindEditor } from "./types";

type Editors = { [K in Kind]: KindEditor<Extract<Definition, { kind: K }>> };

// Add a kind's editor by adding an entry.
export const editors: Editors = {
  rotation: rotationEditor,
};

/**
 * Generic over the union, so the compiler checks this for any number of kinds, not only today's.
 */
function lookUp<D extends Definition>(
  table: { [K in D["kind"]]: KindEditor<Extract<D, { kind: K }>> },
  kind: string,
): KindEditor<D> | undefined {
  // An editor only takes its own kind's definition, so one kind's editor isn't an editor of the
  // union. The cast is safe because callers give an editor the definitions of the kind they looked
  // it up by, which the compiler can't follow.
  return Object.hasOwn(table, kind)
    ? (table[kind as D["kind"]] as unknown as KindEditor<D>)
    : undefined;
}

/** The editor of a kind taken from data or the address, or undefined when there is none. */
export function editorFor(kind: string): KindEditor<Definition> | undefined {
  return lookUp<Definition>(editors, kind);
}
