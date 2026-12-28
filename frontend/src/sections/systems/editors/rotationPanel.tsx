import {
  advanceRotation,
  skipRotation,
  type Primitive,
  type RotationDefinition,
  type RotationDerived,
  type RotationState,
} from "../../../api/systems";
import { Button } from "../../../forms/Button";
import type { StatePanelProps } from "./types";

const WRAPPED = " The rotation wrapped round.";

function itemOf(primitive: Primitive, id: string | null) {
  return (primitive.definition as RotationDefinition).items.find((item) => item.id === id);
}

const cursorId = (primitive: Primitive) =>
  (primitive.state as unknown as RotationState).cursor_item_id;

async function advance({ id, state_version, name }: Primitive) {
  const { primitive, result } = await advanceRotation(id, state_version);
  const done = itemOf(primitive, result.done_item_id)!.label;
  // The turn stays with an unavailable item while a later one is done.
  const held = result.done_item_id !== cursorId(primitive) && !result.cursor_moved;
  const keeps = held ? ` ${itemOf(primitive, cursorId(primitive))!.label} keeps its turn.` : "";
  return {
    primitive,
    message: `${name}: ${done} is done.${keeps}${result.wrapped ? WRAPPED : ""}`,
  };
}

async function skip({ id, state_version, name }: Primitive) {
  const { primitive, result } = await skipRotation(id, state_version);
  const skipped = itemOf(primitive, result.skipped_item_id)!.label;
  return {
    primitive,
    message: `${name}: skipped ${skipped}.${result.wrapped ? WRAPPED : ""}`,
  };
}

export function RotationPanel({ primitive, compact, readOnly, act }: StatePanelProps) {
  const { items } = primitive.definition as RotationDefinition;
  const next = itemOf(primitive, (primitive.derived as unknown as RotationDerived).next_item_id);
  const cursor = itemOf(primitive, cursorId(primitive));
  const none = items.length === 0 ? "no items" : "none available";
  const size = compact ? "small" : "normal";

  return (
    <div className="system-state">
      <dl className="system-values">
        {!compact && (
          <div>
            <dt>Cursor</dt>
            <dd>
              {cursor ? cursor.label : "no items"}
              {cursor && !cursor.available && " (unavailable)"}
            </dd>
          </div>
        )}
        <div>
          <dt>Next</dt>
          <dd>{next ? next.label : none}</dd>
        </div>
      </dl>
      {!readOnly && (
        <div className="system-actions">
          <Button size={size} onClick={() => act(() => advance(primitive))}>
            Advance
          </Button>
          <Button size={size} onClick={() => act(() => skip(primitive))}>
            Skip
          </Button>
        </div>
      )}
    </div>
  );
}
