import {
  useCallback,
  useLayoutEffect,
  useRef,
  useState,
  type FocusEvent,
  type KeyboardEvent,
  type RefObject,
} from "react";

interface RowGridOptions {
  /** Keys of the visible rows, top to bottom. Stable and unique, never an index. */
  rowKeys: readonly string[];
  /** Gets focus when the focused row disappears and no row is left. */
  fallbackRef: RefObject<HTMLElement | null>;
}

interface Position {
  rowKey: string;
  column: number;
}

const NON_TEXT_INPUTS = ["checkbox", "radio", "button", "submit", "reset", "image"];

const columnOf = (control: HTMLElement) => Number(control.dataset.gridColumn);

function rowsOf(grid: HTMLElement | null): HTMLElement[] {
  return grid ? [...grid.querySelectorAll<HTMLElement>("[data-grid-row]")] : [];
}

function controlsOf(row: HTMLElement): HTMLElement[] {
  return [...row.querySelectorAll<HTMLElement>("[data-grid-column]")];
}

function controlAt(row: HTMLElement, column: number): HTMLElement | undefined {
  return controlsOf(row).find((control) => columnOf(control) === column);
}

/** The control in `column`, or the last one of a row that has fewer. */
function nearestControl(row: HTMLElement | undefined, column: number): HTMLElement | undefined {
  return row && (controlAt(row, column) ?? controlsOf(row).at(-1));
}

/** The row and control that `target` is, or null when it isn't one of the grid's controls. */
function locate(grid: HTMLElement | null, target: EventTarget | null) {
  if (!(target instanceof HTMLElement) || !grid?.contains(target)) {
    return null;
  }
  const row = target.closest<HTMLElement>("[data-grid-row]");
  if (!row || target.dataset.gridColumn === undefined) {
    return null;
  }
  return { row, control: target, rowKey: row.dataset.gridRow ?? "", column: columnOf(target) };
}

function isTextEntry(control: HTMLElement): boolean {
  if (control instanceof HTMLInputElement) {
    return !NON_TEXT_INPUTS.includes(control.type);
  }
  return (
    control instanceof HTMLTextAreaElement ||
    control instanceof HTMLSelectElement ||
    control.isContentEditable
  );
}

/** Of the rows that are still there, the next one after `rowKey`, else the nearest earlier one. */
function survivor(
  oldKeys: readonly string[],
  newKeys: readonly string[],
  rowKey: string,
): string | undefined {
  const index = oldKeys.indexOf(rowKey);
  const isLeft = (key: string) => newKeys.includes(key);
  return oldKeys.slice(index + 1).find(isLeft) ?? oldKeys.slice(0, index).reverse().find(isLeft);
}

/**
 * Makes a set of rows one `Tab` stop with arrow keys inside, and keeps focus in place when the
 * focused row disappears. Give the grid and every control an accessible name, and use
 * `aria-disabled`, never `disabled`, on a control: a disabled one can't hold focus.
 */
export function useRowGrid({ rowKeys, fallbackRef }: RowGridOptions) {
  const [active, setActive] = useState<Position | null>(null);
  const gridElement = useRef<HTMLElement | null>(null);
  const previousKeys = useRef(rowKeys);
  /** The column to return to after a row with fewer controls. */
  const rememberedColumn = useRef(0);
  /** The control focus was last on, until focus goes to an element outside the grid. */
  const lastFocused = useRef<HTMLElement | null>(null);

  // A callback, so that the container can be any element type.
  const ref = useCallback((element: HTMLElement | null) => {
    gridElement.current = element;
  }, []);

  const tabStop = active ?? (rowKeys.length > 0 ? { rowKey: rowKeys[0], column: 0 } : null);

  function activate(next: Position | null) {
    if (next?.rowKey !== active?.rowKey || next?.column !== active?.column) {
      setActive(next);
    }
  }

  function moveFocus(row: HTMLElement, control: HTMLElement, column: number) {
    control.focus({ preventScroll: true });
    // After focus(), because onFocus remembers the control's own column.
    rememberedColumn.current = column;
    row.scrollIntoView?.({ block: "nearest" });
  }

  // After every commit, because a row can also lose a control while the rows stay the same.
  useLayoutEffect(() => {
    const oldKeys = previousKeys.current;
    previousKeys.current = rowKeys;

    const focused = locate(gridElement.current, document.activeElement);
    if (focused) {
      activate({ rowKey: focused.rowKey, column: focused.column });
      if (oldKeys.indexOf(focused.rowKey) !== rowKeys.indexOf(focused.rowKey)) {
        focused.row.scrollIntoView?.({ block: "nearest" });
      }
      return;
    }

    // Not every browser sends a blur event for a removed element, so look at the result instead.
    const onPage = document.activeElement === null || document.activeElement === document.body;
    const focusLost = onPage && lastFocused.current?.isConnected === false;
    if (!onPage || focusLost) {
      lastFocused.current = null;
    }

    if (rowKeys.length === 0) {
      rememberedColumn.current = 0;
      activate(null);
      if (focusLost) {
        fallbackRef.current?.focus();
      }
      return;
    }

    let rowKey = rowKeys[0];
    let column = rememberedColumn.current;
    if (active && rowKeys.includes(active.rowKey)) {
      ({ rowKey, column } = active);
    } else if (active) {
      rowKey = survivor(oldKeys, rowKeys, active.rowKey) ?? rowKey;
    }
    const row = rowsOf(gridElement.current).find((element) => element.dataset.gridRow === rowKey);
    const control = nearestControl(row, column);
    activate({ rowKey, column: control ? columnOf(control) : 0 });
    if (focusLost && row && control) {
      moveFocus(row, control, rememberedColumn.current);
    }
  });

  function onFocus(event: FocusEvent<HTMLElement>) {
    const focused = locate(gridElement.current, event.target);
    lastFocused.current = focused?.control ?? null;
    // The same control again (the window got focus back) keeps the remembered column.
    if (focused && (focused.rowKey !== tabStop?.rowKey || focused.column !== tabStop.column)) {
      rememberedColumn.current = focused.column;
      activate({ rowKey: focused.rowKey, column: focused.column });
    }
  }

  function onBlur(event: FocusEvent<HTMLElement>) {
    // Without a relatedTarget, the window lost focus or the control was removed.
    if (event.relatedTarget && !gridElement.current?.contains(event.relatedTarget)) {
      lastFocused.current = null;
    }
  }

  function onKeyDown(event: KeyboardEvent<HTMLElement>) {
    const current = locate(gridElement.current, event.target);
    if (
      !current ||
      event.defaultPrevented ||
      event.altKey ||
      event.ctrlKey ||
      event.metaKey ||
      event.shiftKey ||
      isTextEntry(current.control)
    ) {
      return;
    }

    const { row, control, column } = current;
    const rows = rowsOf(gridElement.current);
    const toRow = (index: number) => {
      const target = rows[index];
      const next = nearestControl(target, rememberedColumn.current);
      if (next && target !== row) {
        moveFocus(target, next, rememberedColumn.current);
      }
    };
    const toColumn = (target: number) => {
      const next = controlAt(row, target);
      if (next) {
        moveFocus(row, next, target);
      }
    };

    switch (event.key) {
      case "ArrowUp":
        toRow(rows.indexOf(row) - 1);
        break;
      case "ArrowDown":
        toRow(rows.indexOf(row) + 1);
        break;
      case "Home":
        toRow(0);
        break;
      case "End":
        toRow(rows.length - 1);
        break;
      case "ArrowLeft":
        toColumn(column - 1);
        break;
      case "ArrowRight":
        toColumn(column + 1);
        break;
      case "Enter":
        // Natively a checkbox only acts on Space. Buttons already act on both.
        if (!(control instanceof HTMLInputElement) || control.type !== "checkbox") {
          return;
        }
        // Once per press: a held key would complete the next rows as focus moves to them.
        if (!event.repeat) {
          control.click();
        }
        break;
      default:
        return;
    }
    event.preventDefault();
  }

  return {
    /** Spread on the container. The caller adds aria-label or aria-labelledby. */
    gridProps: { ref, role: "grid", onKeyDown, onFocus, onBlur } as const,
    /** Spread on each row's element. */
    rowProps: (rowKey: string) => ({ role: "row", "data-grid-row": rowKey }) as const,
    /** Spread on the element around each control. */
    cellProps: { role: "gridcell" } as const,
    /** Spread on each control. `column` counts from 0 with no gaps within a row. */
    controlProps: (rowKey: string, column: number) => ({
      tabIndex: tabStop?.rowKey === rowKey && tabStop.column === column ? 0 : -1,
      "data-grid-column": column,
    }),
  };
}
