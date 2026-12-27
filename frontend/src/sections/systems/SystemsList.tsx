import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router";

import { createSystem, listSystems, type System } from "../../api/systems";
import { Button } from "../../forms/Button";
import { Checkbox, TextField } from "../../forms/fields";
import { FormError } from "../../forms/FormError";
import ErrorBoundary from "../../shell/ErrorBoundary";
import StatusMessage, { useStatusMessage } from "../../ui/StatusMessage";
import {
  ACTIVE_HELP,
  formErrors,
  loadFailure,
  NO_ERRORS,
  PageHeading,
  writeFailure,
} from "./shared";

interface RowsProps {
  systems: readonly System[];
  all: readonly System[];
  parentArchived?: boolean;
}

function Rows({ systems, all, parentArchived = false }: RowsProps) {
  return (
    <ul className="system-list">
      {systems.map((system) => {
        const archived = parentArchived || system.archived_at !== null;
        const subSystems = all.filter((other) => other.parent_id === system.id);
        return (
          <li key={system.id}>
            <div className="system-row">
              <Link className="system-link" to={`/systems/${system.id}`}>
                {system.name}
              </Link>
              {system.is_active && <span className="system-mark-active">active time system</span>}
              {archived && <span className="system-mark">archived</span>}
            </div>
            {subSystems.length > 0 && (
              <Rows systems={subSystems} all={all} parentArchived={archived} />
            )}
          </li>
        );
      })}
    </ul>
  );
}

function ListPage() {
  const [systems, setSystems] = useState<System[] | null>(null);
  const [showArchived, setShowArchived] = useState(false);
  /** Changes to load the list again. */
  const [loads, setLoads] = useState(0);
  const [name, setName] = useState("");
  const [errors, setErrors] = useState(NO_ERRORS);
  const nameField = useRef<HTMLInputElement>(null);
  const sending = useRef(false);
  /** The message about the last failed load, until a load succeeds. */
  const loadError = useRef<number | null>(null);
  const { message, show, clear, dismiss } = useStatusMessage();

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    listSystems(showArchived, signal).then(
      (answer) => {
        if (!signal.aborted) {
          setSystems(answer.systems);
          if (loadError.current !== null) {
            dismiss(loadError.current);
            loadError.current = null;
          }
        }
      },
      (error: unknown) => {
        if (!signal.aborted) {
          loadError.current = show(loadFailure(error), "error");
        }
      },
    );
    return () => controller.abort();
  }, [showArchived, loads, show, dismiss]);

  useEffect(() => {
    if (errors.name !== undefined) {
      nameField.current?.focus();
    }
  }, [errors]);

  async function create(event: FormEvent) {
    event.preventDefault();
    if (sending.current) {
      return;
    }
    sending.current = true;
    setErrors(NO_ERRORS);
    clear();
    try {
      const created = await createSystem({ name });
      // What was typed since it was sent stays.
      setName((now) => (now === name ? "" : now));
      show(`Created ${created.name}.`);
      setLoads((count) => count + 1);
    } catch (error) {
      const fields = formErrors(error, ["name"]);
      if (fields) {
        setErrors(fields);
      } else {
        show(writeFailure(error), "error");
      }
    } finally {
      sending.current = false;
    }
  }

  return (
    <div className="card systems">
      <PageHeading>Systems</PageHeading>
      <StatusMessage message={message} />
      <form onSubmit={(event) => void create(event)} noValidate>
        <FormError messages={errors.others} />
        <TextField
          ref={nameField}
          label="New system name"
          value={name}
          onChange={setName}
          error={errors.name}
        />
        <Button type="submit" variant="main">
          Add system
        </Button>
      </form>
      <div className="system-part">
        <Checkbox label="Show archived" checked={showArchived} onChange={setShowArchived} />
        <p>{ACTIVE_HELP}</p>
        {systems === null && message === null && <p>Loading…</p>}
        {systems?.length === 0 && <p>No systems to show.</p>}
        {systems !== null && (
          <Rows systems={systems.filter((system) => system.parent_id === null)} all={systems} />
        )}
      </div>
    </div>
  );
}

export default function SystemsList() {
  return (
    <ErrorBoundary>
      <ListPage />
    </ErrorBoundary>
  );
}
