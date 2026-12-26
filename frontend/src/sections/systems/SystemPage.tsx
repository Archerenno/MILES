import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { Link, useParams } from "react-router";

import { ApiError } from "../../api/client";
import {
  archiveSystem,
  createSystem,
  getSystem,
  setActiveSystem,
  unarchiveSystem,
  updateSystem,
  type System,
} from "../../api/systems";
import { Button } from "../../forms/Button";
import { TextArea, TextField } from "../../forms/fields";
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

interface Detail {
  system: System;
  subSystems: System[];
  /** Null for a top-level system. */
  parent: System | null;
}

async function loadDetail(id: number, signal?: AbortSignal): Promise<Detail> {
  const { system, sub_systems } = await getSystem(id, false, signal);
  const parent =
    system.parent_id === null ? null : (await getSystem(system.parent_id, false, signal)).system;
  return { system, subSystems: sub_systems, parent };
}

/** An archived system, or one under an archived parent, can't be changed. */
function isReadOnly({ system, parent }: Detail): boolean {
  return system.archived_at !== null || (parent !== null && parent.archived_at !== null);
}

/** Only what the owner has changed. An untouched field follows the server. */
interface Edits {
  name?: string;
  description?: string;
}

/** A held Enter must not work the button that focus has just moved to. */
function ignoreRepeat(event: KeyboardEvent) {
  if (event.repeat && event.key === "Enter") {
    event.preventDefault();
  }
}

function DetailPage({ id }: { id: number }) {
  const [detail, setDetail] = useState<Detail | null>(null);
  const [missing, setMissing] = useState(false);
  const [edits, setEdits] = useState<Edits>({});
  const [errors, setErrors] = useState(NO_ERRORS);
  const [subName, setSubName] = useState("");
  const [subErrors, setSubErrors] = useState(NO_ERRORS);
  const [confirming, setConfirming] = useState(false);
  /** Set to move focus once the buttons have changed. */
  const [focusOn, setFocusOn] = useState<{ button: "cancel" | "archive" } | null>(null);
  const sending = useRef(false);
  const saving = useRef(false);
  const nameField = useRef<HTMLInputElement>(null);
  const descriptionField = useRef<HTMLTextAreaElement>(null);
  const subNameField = useRef<HTMLInputElement>(null);
  const archiveButton = useRef<HTMLButtonElement>(null);
  const cancelButton = useRef<HTMLButtonElement>(null);
  const { message, show, clear } = useStatusMessage();

  /** Loads the page again. Null, with a message, when it can't. */
  const refresh = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const loaded = await loadDetail(id, signal);
        if (!signal?.aborted) {
          setDetail(loaded);
        }
        return loaded;
      } catch (error) {
        if (!signal?.aborted) {
          if (error instanceof ApiError && error.status === 404) {
            setMissing(true);
          } else {
            show(loadFailure(error), "error");
          }
        }
        return null;
      }
    },
    [id, show],
  );

  useEffect(() => {
    const controller = new AbortController();
    void refresh(controller.signal);
    return () => controller.abort();
  }, [refresh]);

  useEffect(() => {
    if (errors.name !== undefined) {
      nameField.current?.focus();
    } else if (errors.description !== undefined) {
      descriptionField.current?.focus();
    }
  }, [errors]);

  useEffect(() => {
    if (subErrors.name !== undefined) {
      subNameField.current?.focus();
    }
  }, [subErrors]);

  useEffect(() => {
    if (focusOn !== null) {
      (focusOn.button === "cancel" ? cancelButton : archiveButton).current?.focus();
    }
  }, [focusOn]);

  if (missing) {
    return <Missing />;
  }

  /**
   * One change at a time, so a second Enter can't reuse a version. A refusal because something
   * changed elsewhere loads the page again, and the change isn't repeated.
   */
  async function write(
    change: () => Promise<void>,
    {
      onFields,
      onConflict,
    }: {
      onFields?: (error: unknown) => boolean;
      /** The message for a refusal, chosen from what was loaded again. */
      onConflict?: (loaded: Detail, staleWrite: boolean) => string | undefined;
    } = {},
  ) {
    if (sending.current) {
      return;
    }
    sending.current = true;
    setErrors(NO_ERRORS);
    setSubErrors(NO_ERRORS);
    clear();
    try {
      await change();
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        const staleWrite = error.code === "stale_write";
        const loaded = await refresh();
        if (loaded) {
          show(
            onConflict?.(loaded, staleWrite) ??
              (staleWrite
                ? "This changed elsewhere, so nothing was saved. It's loaded again."
                : writeFailure(error)),
            "error",
          );
        }
      } else if (!onFields?.(error)) {
        show(writeFailure(error), "error");
      }
    } finally {
      sending.current = false;
    }
  }

  const replace = (system: System) => setDetail((now) => now && { ...now, system });

  function content({ system, subSystems, parent }: Detail) {
    const topLevel = system.parent_id === null;
    const ownArchived = system.archived_at !== null;
    const parentArchived = parent !== null && parent.archived_at !== null;
    const readOnly = isReadOnly({ system, subSystems, parent });
    const name = edits.name ?? system.name;
    const description = edits.description ?? system.description;

    function edit(field: keyof Edits, value: string) {
      // During a save the stored value is about to change, so what is typed is kept until then.
      const untouched = !saving.current && value === system[field];
      setEdits((now) => ({ ...now, [field]: untouched ? undefined : value }));
    }

    function save(event: FormEvent) {
      event.preventDefault();
      if (readOnly) {
        return;
      }
      void write(
        async () => {
          let saved: System | undefined;
          saving.current = true;
          try {
            saved = await updateSystem(id, {
              expected_version: system.version,
              name,
              description,
            });
            replace(saved);
            show("Saved.");
          } finally {
            saving.current = false;
            const stored = saved ?? system;
            // What was typed since it was sent stays, unless it matches what is stored.
            setEdits((now) => {
              const left = (field: keyof Edits) =>
                (saved && now[field] === edits[field]) || now[field] === stored[field]
                  ? undefined
                  : now[field];
              return { name: left("name"), description: left("description") };
            });
          }
        },
        {
          onConflict: (loaded, staleWrite) => {
            if (isReadOnly(loaded)) {
              return "This was archived elsewhere, so your edit wasn't saved. Any text you changed is still shown here, unsaved.";
            }
            return staleWrite
              ? "This changed elsewhere, so it wasn't saved. Your edits are kept: save again to replace the newer version."
              : undefined;
          },
          onFields: (error) => {
            const fields = formErrors(error, ["name", "description"]);
            if (fields) {
              setErrors(fields);
            }
            return fields !== null;
          },
        },
      );
    }

    function addSubSystem(event: FormEvent) {
      event.preventDefault();
      void write(
        async () => {
          const created = await createSystem({ name: subName, parent_id: id });
          setSubName((now) => (now === subName ? "" : now));
          if (await refresh()) {
            show(`Created ${created.name}.`);
          }
        },
        {
          onFields: (error) => {
            const fields = formErrors(error, ["name"]);
            if (fields) {
              setSubErrors(fields);
            }
            return fields !== null;
          },
        },
      );
    }

    function setActive(systemId: number | null) {
      void write(async () => {
        const answer = await setActiveSystem(systemId);
        replace({ ...system, is_active: answer.system_id === system.id });
        show(
          answer.system_id === null
            ? "The active time system is cleared."
            : "This is now the active time system.",
        );
      });
    }

    function setArchived(archive: boolean) {
      void write(async () => {
        const send = archive ? archiveSystem : unarchiveSystem;
        try {
          replace(await send(id, system.version));
        } finally {
          setConfirming(false);
          setFocusOn({ button: "archive" });
        }
        if (archive) {
          setEdits({});
        }
        // Archiving hides the sub-systems, and unarchiving shows them again.
        if (await refresh()) {
          show(archive ? "Archived." : "Unarchived.");
        }
      });
    }

    function confirmArchive(asking: boolean) {
      setConfirming(asking);
      setFocusOn({ button: asking ? "cancel" : "archive" });
    }

    return (
      <>
        {parent !== null && (
          <p>
            Part of{" "}
            <Link className="system-link" to={`/systems/${parent.id}`}>
              {parent.name}
            </Link>
          </p>
        )}
        {system.is_active && <p className="system-mark-active">active time system</p>}
        {ownArchived && <p>This system is archived. Unarchive it to change it.</p>}
        {parentArchived && (
          <p>The system this is part of is archived. Unarchive that one to change this.</p>
        )}

        <form onSubmit={save} noValidate>
          <FormError messages={errors.others} />
          <TextField
            ref={nameField}
            label="Name"
            value={name}
            onChange={(value) => edit("name", value)}
            readOnly={readOnly}
            error={errors.name}
          />
          <TextArea
            ref={descriptionField}
            label="Description"
            value={description}
            onChange={(value) => edit("description", value)}
            readOnly={readOnly}
            error={errors.description}
          />
          {!readOnly && (
            <Button type="submit" variant="main">
              Save
            </Button>
          )}
        </form>

        {topLevel && !ownArchived && (
          <section className="system-part" aria-label="Active time system">
            <h2>Active time system</h2>
            <p>{ACTIVE_HELP}</p>
            <Button onClick={() => setActive(system.is_active ? null : system.id)}>
              {system.is_active ? "Clear active time system" : "Set as active time system"}
            </Button>
          </section>
        )}

        {topLevel && !ownArchived && (
          <section className="system-part" aria-label="Sub-systems">
            <h2>Sub-systems</h2>
            {subSystems.length > 0 && (
              <ul className="system-list">
                {subSystems.map((sub) => (
                  <li key={sub.id}>
                    <div className="system-row">
                      <Link className="system-link" to={`/systems/${sub.id}`}>
                        {sub.name}
                      </Link>
                    </div>
                  </li>
                ))}
              </ul>
            )}
            <form onSubmit={addSubSystem} noValidate>
              <FormError messages={subErrors.others} />
              <TextField
                ref={subNameField}
                label="New sub-system name"
                value={subName}
                onChange={setSubName}
                error={subErrors.name}
              />
              <Button type="submit">Add sub-system</Button>
            </form>
          </section>
        )}

        {!parentArchived && (
          <div className="system-part system-actions" onKeyDown={ignoreRepeat}>
            {/* Keyed, so that one button's node, with focus, never turns into another. */}
            {ownArchived ? (
              <Button key="unarchive" ref={archiveButton} onClick={() => setArchived(false)}>
                Unarchive
              </Button>
            ) : confirming ? (
              <>
                <Button key="confirm" onClick={() => setArchived(true)}>
                  Confirm archive
                </Button>
                <Button key="cancel" ref={cancelButton} onClick={() => confirmArchive(false)}>
                  Cancel
                </Button>
              </>
            ) : (
              <Button key="archive" ref={archiveButton} onClick={() => confirmArchive(true)}>
                Archive
              </Button>
            )}
          </div>
        )}
      </>
    );
  }

  return (
    <div className="card systems">
      <Link className="system-link" to="/systems">
        All systems
      </Link>
      <PageHeading>{detail === null ? "System" : detail.system.name}</PageHeading>
      <StatusMessage message={message} />
      {detail === null ? message === null && <p>Loading…</p> : content(detail)}
    </div>
  );
}

function Missing() {
  return (
    <div className="card systems">
      <PageHeading>System not found</PageHeading>
      <p>There is no system at this address.</p>
      <Link className="system-link" to="/systems">
        All systems
      </Link>
    </div>
  );
}

export default function SystemPage() {
  const { systemId = "" } = useParams();
  // Keyed: another system starts with its own focus, edits and confirmation.
  return (
    <ErrorBoundary key={systemId}>
      {/^[1-9]\d{0,14}$/.test(systemId) ? <DetailPage id={Number(systemId)} /> : <Missing />}
    </ErrorBoundary>
  );
}
