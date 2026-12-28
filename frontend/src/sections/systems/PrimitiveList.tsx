import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";

import { getSystem, type Primitive } from "../../api/systems";
import { Button } from "../../forms/Button";
import { Checkbox, SelectField } from "../../forms/fields";
import { FormError } from "../../forms/FormError";
import { useHeldKeyGuard } from "../../ui/useHeldKeyGuard";
import { editorFor, editors } from "./editors/registry";
import type { StateOutcome } from "./editors/types";
import { loadFailure } from "./shared";
import { StatePanel } from "./stateActions";

const KINDS = Object.entries(editors).map(([value, { label }]) => ({ value, label }));

interface PrimitiveListProps {
  systemId: number;
  /** Without the archived ones. */
  primitives: Primitive[];
  readOnly: boolean;
  onStateAction: (id: number, send: () => Promise<StateOutcome>) => void;
}

export default function PrimitiveList({
  systemId,
  primitives,
  readOnly,
  onStateAction,
}: PrimitiveListProps) {
  const [showArchived, setShowArchived] = useState(false);
  /** Everything, archived too, once it's asked for. */
  const [all, setAll] = useState<Primitive[] | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const [kind, setKind] = useState(KINDS[0]!.value);
  const navigate = useNavigate();
  const guardHeldKeys = useHeldKeyGuard();

  // Again when the page reloads its list, so that an archived system's primitives stay current.
  useEffect(() => {
    if (!showArchived) {
      return;
    }
    const controller = new AbortController();
    void (async () => {
      try {
        const answer = await getSystem(systemId, true, controller.signal);
        if (!controller.signal.aborted) {
          setAll(answer.primitives);
          setFailure(null);
        }
      } catch (error) {
        if (!controller.signal.aborted) {
          setFailure(loadFailure(error));
        }
      }
    })();
    return () => controller.abort();
  }, [systemId, showArchived, primitives]);

  const shown = showArchived && all !== null ? all : primitives;

  function add(event: FormEvent) {
    event.preventDefault();
    void navigate(`/systems/${systemId}/primitives/new/${kind}`);
  }

  return (
    <section className="system-part" aria-label="Primitives">
      <h2>Primitives</h2>
      <Checkbox label="Show archived primitives" checked={showArchived} onChange={setShowArchived} />
      <FormError messages={failure === null ? [] : [failure]} />
      {shown.length === 0 ? (
        <p>No primitives to show.</p>
      ) : (
        <ul className="system-list">
          {shown.map((primitive) => {
            const editor = editorFor(primitive.kind);
            return (
              <li key={primitive.id}>
                <div className="system-row">
                  <Link
                    className="system-link"
                    to={`/systems/${systemId}/primitives/${primitive.id}`}
                  >
                    {primitive.name}
                  </Link>
                  <span className="system-mark">{editor?.label ?? primitive.kind}</span>
                  <span className="system-summary">{editor?.summary(primitive.definition)}</span>
                  {primitive.archived_at !== null && <span className="system-mark">archived</span>}
                </div>
                <StatePanel
                  primitive={primitive}
                  compact
                  readOnly={readOnly || primitive.archived_at !== null}
                  act={(send) => onStateAction(primitive.id, send)}
                />
              </li>
            );
          })}
        </ul>
      )}
      {!readOnly && (
        <form onSubmit={add} {...guardHeldKeys}>
          <SelectField label="Kind" value={kind} options={KINDS} onChange={setKind} />
          <Button type="submit">Add primitive</Button>
        </form>
      )}
    </section>
  );
}
