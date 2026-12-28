// What every kind's state panel shares, on both pages that show one.

import { useRef } from "react";

import { ApiError } from "../../api/client";
import type { Primitive } from "../../api/systems";
import { useHeldKeyGuard } from "../../ui/useHeldKeyGuard";
import type { StatusTone } from "../../ui/StatusMessage";
import { editorFor } from "./editors/registry";
import type { StateOutcome, StatePanelProps } from "./editors/types";
import { writeFailure } from "./shared";

const STALE = "This changed elsewhere, so nothing was done. This is the current value.";

/** The later of two copies, so that an answer that arrives late undoes nothing. */
export function newest(current: Primitive, incoming: Primitive): Primitive {
  const older =
    incoming.state_version < current.state_version ||
    incoming.definition_version < current.definition_version;
  return older ? current : incoming;
}

interface StateActionPage {
  /** Loads the page again. Null when it couldn't, after saying why. */
  reload: () => Promise<unknown>;
  replace: (primitive: Primitive) => void;
  show: (text: string, tone?: StatusTone) => void;
  clear: () => void;
}

/**
 * Runs state actions, one at a time for each primitive. A refusal because of what is stored loads
 * the page again, and the action is never sent again by itself.
 */
export function useStateActions({ reload, replace, show, clear }: StateActionPage) {
  const sending = useRef(new Set<number>());

  return async (id: number, send: () => Promise<StateOutcome>) => {
    if (sending.current.has(id)) {
      return;
    }
    sending.current.add(id);
    clear();
    try {
      const { primitive, message } = await send();
      replace(primitive);
      show(message);
    } catch (error) {
      if (!(error instanceof ApiError) || error.status !== 409) {
        show(writeFailure(error), "error");
      } else if (await reload()) {
        show(error.code === "stale_write" ? STALE : writeFailure(error), "error");
      }
    } finally {
      sending.current.delete(id);
    }
  };
}

/** The panel of the primitive's kind. Nothing for a kind without state. */
export function StatePanel(props: StatePanelProps) {
  // A held Enter must not take a second turn.
  const guardHeldKeys = useHeldKeyGuard();
  const Panel = editorFor(props.primitive.kind)?.StatePanel;
  return (
    Panel && (
      <div {...guardHeldKeys}>
        <Panel {...props} />
      </div>
    )
  );
}
