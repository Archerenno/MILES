import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { useLocation, useNavigate } from "react-router";

import type { Section } from "../sections/registry";
import { sectionFor } from "../sections/sectionFor";
import { useHeldKeyGuard } from "../ui/useHeldKeyGuard";
import { actionsFor, allActions, OPEN_PALETTE, type Action, type ActionContext } from "./registry";
import { search } from "./search";
import { formatShortcut, matchesShortcut } from "./shortcuts";

interface CommandsProps {
  sections: readonly Section[];
  actions: readonly Action[];
  /** Shown in the dock, before the command line. */
  beside?: ReactNode;
}

type Overlay = "palette" | "help";

/**
 * The command line, the palette, the shortcut help and the one listener for registry shortcuts.
 * Mounted once, in the shell.
 */
export function Commands({ sections, actions, beside }: CommandsProps) {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [overlay, setOverlay] = useState<Overlay | null>(null);
  const here = actionsFor(allActions(sections, actions), sectionFor(sections, pathname)?.id);

  const context: ActionContext = {
    navigate: (path) => void navigate(path),
    openPalette: () => setOverlay("palette"),
    openHelp: () => setOverlay("help"),
  };

  // No dependency list: the listener always sees the current screen's actions.
  useEffect(() => {
    // On the window, so that a section's own handler and the reason prompt's come first.
    function onKeyDown(event: globalThis.KeyboardEvent) {
      if (event.defaultPrevented) {
        return;
      }
      const action = here.find(
        ({ shortcut }) => shortcut !== undefined && matchesShortcut(shortcut, event),
      );
      if (!action) {
        return;
      }
      // A held key runs nothing again, and a modal dialog has the keyboard.
      // A chord is still kept from the browser.
      if (event.repeat || document.querySelector("dialog[open]")) {
        if (action.shortcut?.ctrl || action.shortcut?.alt) {
          event.preventDefault();
        }
        return;
      }
      event.preventDefault();
      action.run(context);
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  });

  /** Forgets the overlay, unless something else has taken its place. */
  function closed(which: Overlay) {
    setOverlay((current) => (current === which ? null : current));
  }

  return (
    <>
      <div className="command-dock">
        {beside}
        <button
          type="button"
          className="command-line"
          aria-haspopup="dialog"
          aria-keyshortcuts="Control+K"
          aria-label="Command palette"
          onClick={() => setOverlay("palette")}
        >
          <span className="command-prompt" aria-hidden="true">
            &gt;
          </span>
          <kbd className="command-hint">Ctrl K</kbd>
        </button>
      </div>
      {overlay === "palette" && (
        <Modal className="palette" label="Command palette" onClosed={() => closed("palette")}>
          {(close) => (
            <Palette
              actions={here.filter(({ id }) => id !== OPEN_PALETTE)}
              onRun={(action) => {
                // Closed first: closing gives focus back, so the action starts from where the owner was.
                close();
                action.run(context);
              }}
            />
          )}
        </Modal>
      )}
      {overlay === "help" && (
        <Modal className="help" label="Keyboard shortcuts" onClosed={() => closed("help")}>
          {(close) => <Help actions={here} onClose={close} />}
        </Modal>
      )}
    </>
  );
}

interface ModalProps {
  className: string;
  label: string;
  onClosed: () => void;
  children: (close: () => void) => ReactNode;
}

/**
 * A native modal dialog, open for as long as it's mounted. Esc closes it. The browser focuses its
 * first control, and gives focus back on `close()`.
 */
function Modal({ className, label, onClosed, children }: ModalProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const done = useRef(false);
  const guardHeldKeys = useHeldKeyGuard();

  useEffect(() => {
    // StrictMode runs this twice.
    if (!dialog.current?.open) {
      dialog.current?.showModal();
    }
  }, []);

  // Once only: the native `close` event follows a call to `close()` a moment later.
  function finish() {
    if (!done.current) {
      done.current = true;
      dialog.current?.close();
      onClosed();
    }
  }

  return (
    <dialog
      ref={dialog}
      className={`dialog ${className}`}
      aria-label={label}
      onClose={finish}
      onKeyDownCapture={guardHeldKeys}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          event.preventDefault();
          finish();
        }
      }}
    >
      {children(finish)}
    </dialog>
  );
}

function Palette({ actions, onRun }: { actions: Action[]; onRun: (action: Action) => void }) {
  const id = useId();
  const [query, setQuery] = useState("");
  const [index, setIndex] = useState(0);
  const found = search(actions, query);
  const active = found[index];
  const activeId = active && `${id}-${active.id}`;

  useEffect(() => {
    if (activeId) {
      // Optional call: jsdom doesn't implement it.
      document.getElementById(activeId)?.scrollIntoView?.({ block: "nearest" });
    }
  }, [activeId]);

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : -1;
      if (found.length > 0) {
        setIndex((index + step + found.length) % found.length);
      }
    } else if (event.key === "Enter") {
      event.preventDefault();
      if (active && !event.repeat) {
        onRun(active);
      }
    }
  }

  return (
    <div className="dialog-body">
      <div className="palette-input">
        <span className="command-prompt" aria-hidden="true">
          &gt;
        </span>
        <input
          type="text"
          role="combobox"
          aria-label="Search actions"
          aria-expanded="true"
          aria-controls={`${id}-list`}
          aria-autocomplete="list"
          aria-activedescendant={activeId}
          autoComplete="off"
          spellCheck={false}
          value={query}
          onChange={(event) => {
            setQuery(event.target.value);
            setIndex(0);
          }}
          onKeyDown={onKeyDown}
        />
      </div>
      <ul className="palette-list" id={`${id}-list`} role="listbox" aria-label="Actions">
        {found.map((action, position) => (
          <li
            key={action.id}
            id={`${id}-${action.id}`}
            className="palette-option"
            role="option"
            aria-selected={action === active}
            // Keeps focus in the field.
            onMouseDown={(event) => event.preventDefault()}
            onMouseMove={() => setIndex(position)}
            onClick={() => onRun(action)}
          >
            <span>{action.label}</span>
            {action.shortcut && <kbd className="key">{formatShortcut(action.shortcut)}</kbd>}
          </li>
        ))}
      </ul>
      {/* Stays mounted, so that a screen reader hears it. */}
      <p className="palette-empty" role="status">
        {found.length === 0 && "No matching action"}
      </p>
    </div>
  );
}

function Help({ actions, onClose }: { actions: Action[]; onClose: () => void }) {
  return (
    <div className="dialog-body">
      <h2>Keyboard shortcuts</h2>
      <ul className="rows">
        {actions.map(
          ({ id, label, shortcut }) =>
            shortcut && (
              <li key={id} className="row help-row">
                <span>{label}</span>
                <kbd className="key">{formatShortcut(shortcut)}</kbd>
              </li>
            ),
        )}
      </ul>
      <div className="dialog-actions">
        <button type="button" className="button" onClick={onClose}>
          Close <kbd className="button-key">Esc</kbd>
        </button>
      </div>
    </div>
  );
}
