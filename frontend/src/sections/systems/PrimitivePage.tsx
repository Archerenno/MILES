import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";

import { ApiError } from "../../api/client";
import {
  archivePrimitive,
  createPrimitive,
  getPrimitive,
  unarchivePrimitive,
  updatePrimitive,
  type Definition,
  type Primitive,
} from "../../api/systems";
import { Button } from "../../forms/Button";
import { TextArea, TextField } from "../../forms/fields";
import { FormError } from "../../forms/FormError";
import ErrorBoundary from "../../shell/ErrorBoundary";
import StatusMessage, { useStatusMessage } from "../../ui/StatusMessage";
import { useHeldKeyGuard } from "../../ui/useHeldKeyGuard";
import {
  getEntry,
  newKey,
  primitiveKey,
  sameValues,
  setDraft,
  setSaving,
  useDraft,
  type Values,
} from "./drafts";
import { editorFor } from "./editors/registry";
import type { KindEditor } from "./editors/types";
import { errorsByKey, fieldKey } from "./errorPlaces";
import {
  ArchiveControls,
  isReadOnly,
  loadDetail,
  loadFailure,
  Missing,
  PageHeading,
  readId,
  writeFailure,
  type Detail,
} from "./shared";
import { newest, StatePanel, useStateActions } from "./stateActions";

interface Loaded {
  detail: Detail;
  /** Null on the page of a new one. */
  primitive: Primitive | null;
}

interface EditorPageProps {
  systemId: number;
  /** Null for a new primitive. */
  primitiveId: number | null;
  /** The kind of a new one. */
  kind: string | null;
}

function valuesOf({ name, notes, definition }: Values): Values {
  return { name, notes, definition };
}

function EditorPage({ systemId, primitiveId, kind }: EditorPageProps) {
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [missing, setMissing] = useState(false);
  /** The server's messages by control key. */
  const [errors, setErrors] = useState<Record<string, string>>({});
  /** The messages that no control on the page takes. */
  const [others, setOthers] = useState<string[]>([]);
  /** Set to move focus once the page shows what was loaded again. */
  const [focusOn, setFocusOn] = useState<{ target: "notice" | "name" } | null>(null);
  const form = useRef<HTMLFormElement>(null);
  const nameField = useRef<HTMLInputElement>(null);
  const notice = useRef<HTMLDivElement>(null);
  const mounted = useRef(false);
  const navigate = useNavigate();
  const location = useLocation();
  const { message, show, clear } = useStatusMessage();
  const guardHeldKeys = useHeldKeyGuard();

  const key = primitiveId === null ? newKey(systemId, kind!) : primitiveKey(primitiveId);
  const draft = useDraft(key);
  const [empty] = useState(() => (kind === null ? undefined : editorFor(kind)?.emptyDefinition()));

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  useEffect(() => {
    if ((location.state as { saved?: boolean } | null)?.saved) {
      show("Saved.");
      // Used once: the browser keeps an entry's state across a reload and Back.
      void navigate(location.pathname, { replace: true, state: null });
    }
  }, [location.pathname, location.state, navigate, show]);

  const fail = useCallback(
    (error: unknown) => {
      if (error instanceof ApiError && error.status === 404) {
        setMissing(true);
      } else {
        show(loadFailure(error), "error");
      }
    },
    [show],
  );

  /** Loads both again, so the page shows what a refusal was about. */
  const reload = useCallback(async () => {
    const [detail, latest] = await Promise.all([
      loadDetail(systemId),
      primitiveId === null ? null : getPrimitive(primitiveId),
    ]);
    setLoaded({ detail, primitive: latest });
    return latest;
  }, [systemId, primitiveId]);

  // It never touches the draft: a state action leaves the definition alone.
  const runStateAction = useStateActions({
    reload: async () => {
      try {
        return await reload();
      } catch (error) {
        fail(error);
        return null;
      }
    },
    replace: (incoming) =>
      setLoaded(
        (now) =>
          now?.primitive
            ? { ...now, primitive: newest(now.primitive, incoming) }
            : now,
      ),
    show,
    clear,
  });

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    void (async () => {
      // A write made before the page was left is answered first, so what loads includes it.
      await getEntry(key).saving;
      if (signal.aborted) {
        return;
      }
      try {
        const [detail, primitive] = await Promise.all([
          loadDetail(systemId, signal),
          primitiveId === null ? null : getPrimitive(primitiveId, signal),
        ]);
        if (signal.aborted) {
          return;
        }
        // Edits that match what is stored by now are no edits.
        const kept = getEntry(key);
        if (primitive && kept.draft && sameValues(kept.draft, primitive)) {
          setDraft(key, undefined);
        }
        setLoaded({ detail, primitive });
      } catch (error) {
        if (!signal.aborted) {
          fail(error);
        }
      }
    })();
    return () => controller.abort();
  }, [systemId, primitiveId, key, fail]);

  // Before paint: the first control with a message takes focus, and a message that has no control
  // is listed at the top.
  useLayoutEffect(() => {
    const placed = new Set<string>();
    let first: HTMLElement | undefined;
    for (const control of form.current?.querySelectorAll<HTMLElement>("[data-loc]") ?? []) {
      const loc = control.dataset.loc!;
      if (errors[loc] !== undefined) {
        placed.add(loc);
        first ??= control;
      }
    }
    setOthers(
      Object.entries(errors)
        .filter(([loc]) => !placed.has(loc))
        .map(([, msg]) => msg),
    );
    first?.focus();
  }, [errors]);

  useEffect(() => {
    if (focusOn !== null) {
      (focusOn.target === "name" ? nameField : notice).current?.focus();
    }
  }, [focusOn]);

  const primitive = loaded?.primitive ?? null;
  if (missing || (primitive !== null && primitive.system_id !== systemId)) {
    return <Missing what="primitive" />;
  }

  function content({ detail, primitive }: Loaded) {
    const definitionKind = primitive?.definition.kind ?? empty!.kind;
    const editor: KindEditor<Definition> = editorFor(definitionKind)!;
    const stored: Values = primitive ?? { name: "", notes: "", definition: empty! };
    const values: Values = draft ?? stored;
    const archived = primitive !== null && primitive.archived_at !== null;
    const systemArchived = isReadOnly(detail);
    const readOnly = archived || systemArchived;
    /** The edits began from a version that has been replaced. */
    const stale =
      primitive !== null &&
      draft !== undefined &&
      draft.baseVersion !== primitive.definition_version;

    function change(part: Partial<Values>) {
      const next = {
        ...valuesOf(values),
        ...part,
        baseVersion: draft ? draft.baseVersion : (primitive?.definition_version ?? null),
      };
      // During a save the stored values are about to change, so the edits are kept until then.
      const unchanged = !getEntry(key).saving && sameValues(next, stored);
      setDraft(key, unchanged ? undefined : next);
    }

    /** One write at a time, also across leaving the page and coming back. */
    async function write(send: () => Promise<void>) {
      if (getEntry(key).saving) {
        return;
      }
      let answered = () => {};
      setSaving(key, new Promise((resolve) => (answered = resolve)));
      setErrors({});
      clear();
      try {
        await send();
      } finally {
        setSaving(key, undefined);
        answered();
      }
    }

    async function refused(error: unknown) {
      if (!(error instanceof ApiError) || error.status !== 409) {
        show(writeFailure(error), "error");
        return;
      }
      try {
        await reload();
      } catch (loading) {
        fail(loading);
        return;
      }
      show(
        error.code === "stale_write"
          ? "This changed elsewhere, so nothing was saved."
          : writeFailure(error),
        "error",
      );
      setFocusOn({ target: "notice" });
    }

    /** Sends the whole definition. `version` is what the stored one must still be at. */
    async function send(version: number | null) {
      const sent = getEntry(key).draft;
      const body = valuesOf(sent ?? stored);
      let saved: Primitive;
      try {
        saved =
          primitiveId === null
            ? await createPrimitive(systemId, body)
            : await updatePrimitive(primitiveId, {
                expected_definition_version: version!,
                ...body,
              });
      } catch (error) {
        if (error instanceof ApiError && error.status === 422 && error.errors?.length) {
          setErrors(errorsByKey(error.errors, body));
        } else {
          await refused(error);
        }
        return;
      }
      // What was typed since it was sent stays, unless it matches what is stored.
      const now = getEntry(key).draft;
      const left =
        now === sent || now === undefined || sameValues(now, saved)
          ? undefined
          : { ...now, baseVersion: saved.definition_version };
      setDraft(key, undefined);
      if (left) {
        setDraft(primitiveKey(saved.id), left);
      }
      if (primitiveId !== null) {
        setLoaded({ detail, primitive: saved });
        show("Saved.");
      } else if (mounted.current) {
        void navigate(`/systems/${systemId}/primitives/${saved.id}`, {
          replace: true,
          state: { saved: true },
        });
      }
    }

    function save(event: FormEvent) {
      event.preventDefault();
      if (!readOnly) {
        void write(() => send(draft ? draft.baseVersion : (primitive?.definition_version ?? null)));
      }
    }

    function saveAgain() {
      void write(async () => {
        let latest: Primitive | null;
        try {
          latest = await reload();
        } catch (error) {
          fail(error);
          return;
        }
        // The buttons are about to go, and focus with them.
        setFocusOn({ target: "name" });
        await send(latest!.definition_version);
      });
    }

    function loadLatest() {
      void write(async () => {
        try {
          await reload();
        } catch (error) {
          fail(error);
          return;
        }
        setDraft(key, undefined);
        setFocusOn({ target: "name" });
        show("Loaded the latest version.");
      });
    }

    function setArchived(archive: boolean) {
      return write(async () => {
        const change = archive ? archivePrimitive : unarchivePrimitive;
        const version = primitive!.definition_version;
        let answer: Primitive;
        try {
          answer = await change(primitive!.id, version);
        } catch (error) {
          await refused(error);
          return;
        }
        // Archiving changes no content, so edits made from this version still follow it.
        const now = getEntry(key).draft;
        if (now && now.baseVersion === version) {
          setDraft(key, { ...now, baseVersion: answer.definition_version });
        }
        setLoaded({ detail, primitive: answer });
        show(archive ? "Archived." : "Unarchived.");
      });
    }

    const field = (...path: string[]) => {
      const loc = fieldKey("definition", ...path);
      return { "data-loc": loc, error: errors[loc] };
    };
    const own = (name: "name" | "notes") => {
      const loc = fieldKey(name);
      return { "data-loc": loc, error: errors[loc] };
    };

    return (
      <>
        <p>
          {editor.label} in{" "}
          <Link className="system-link" to={`/systems/${detail.system.id}`}>
            {detail.system.name}
          </Link>
        </p>
        {archived && <p>This primitive is archived. Unarchive it to change it.</p>}
        {systemArchived && <p>Its system is archived. Unarchive that one to change this.</p>}
        {primitive !== null && editor.StatePanel && (
          <section className="system-part">
            <h2>State</h2>
            <StatePanel
              primitive={primitive}
              compact={false}
              readOnly={readOnly}
              act={(send) => void runStateAction(primitive.id, send)}
            />
          </section>
        )}
        {draft !== undefined && <p className="system-unsaved">unsaved changes</p>}
        {stale && (
          <div ref={notice} className="system-notice" tabIndex={-1}>
            <p>
              This changed elsewhere since your edits began, and your edits are kept.
              {readOnly
                ? " Load the latest to drop them."
                : " Save again to replace the newer version, or load the latest and lose your edits."}
            </p>
            <div className="system-actions">
              {!readOnly && <Button onClick={saveAgain}>Save again</Button>}
              <Button onClick={loadLatest}>Load latest</Button>
            </div>
          </div>
        )}

        <form ref={form} onSubmit={save} noValidate {...guardHeldKeys}>
          <FormError messages={others} />
          <TextField
            ref={nameField}
            label="Name"
            value={values.name}
            onChange={(name) => change({ name })}
            readOnly={readOnly}
            {...own("name")}
          />
          <TextArea
            label="Notes"
            value={values.notes}
            onChange={(notes) => change({ notes })}
            readOnly={readOnly}
            {...own("notes")}
          />
          <fieldset className="system-definition" disabled={readOnly}>
            <editor.Editor
              definition={values.definition}
              onChange={(definition) => change({ definition })}
              field={field}
            />
          </fieldset>
          {!readOnly && !stale && (
            <Button type="submit" variant="main">
              Save
            </Button>
          )}
        </form>

        {primitive !== null && !systemArchived && (
          <ArchiveControls archived={archived} onChange={setArchived} />
        )}
      </>
    );
  }

  const title =
    kind === null ? (primitive?.name ?? "Primitive") : `New ${editorFor(kind)!.label.toLowerCase()}`;

  return (
    <div className="card systems">
      <Link className="system-link" to="/systems">
        All systems
      </Link>
      <PageHeading>{title}</PageHeading>
      <StatusMessage message={message} />
      {loaded === null ? message === null && <p>Loading…</p> : content(loaded)}
    </div>
  );
}

export default function PrimitivePage() {
  const { systemId = "", primitiveId, kind } = useParams();
  const system = readId(systemId);
  const primitive = primitiveId === undefined ? null : readId(primitiveId);
  const known = kind === undefined ? primitive !== null : editorFor(kind) !== undefined;
  // Keyed: another primitive starts with its own focus, errors and confirmation.
  const key = `${systemId}/${primitiveId ?? `new/${kind}`}`;
  return (
    <ErrorBoundary key={key}>
      {system === null || !known ? (
        <Missing what="primitive" />
      ) : (
        <EditorPage systemId={system} primitiveId={primitive} kind={kind ?? null} />
      )}
    </ErrorBoundary>
  );
}
