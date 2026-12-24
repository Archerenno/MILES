import { createEvent, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode, useRef, useState, type KeyboardEvent } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { useRowGrid } from "./useRowGrid";
import source from "./useRowGrid.ts?raw";

interface Row {
  name: string;
  /** The controls after the "Done" checkbox. "Note" is a text field, "Level" a slider, the others are buttons. */
  controls: string[];
}

const full = ["Open", "Move"];
const alpha: Row = { name: "Alpha", controls: full };
const bravo: Row = { name: "Bravo", controls: full };
const short: Row = { name: "Short", controls: ["Open"] };
const delta: Row = { name: "Delta", controls: full };
const allRows = [alpha, bravo, short, delta];

interface TestListProps {
  rows: Row[];
  onPress?: (label: string) => void;
  onToggle?: (name: string) => void;
  onControlKeyDown?: (event: KeyboardEvent) => void;
}

function TestList({ rows, onPress, onToggle, onControlKeyDown }: TestListProps) {
  const fallbackRef = useRef<HTMLInputElement>(null);
  const grid = useRowGrid({ rowKeys: rows.map((row) => row.name), fallbackRef });
  return (
    <>
      <input ref={fallbackRef} aria-label="Quick add" />
      <div {...grid.gridProps} aria-label="Test rows">
        {rows.map(({ name, controls }) => (
          <div key={name} {...grid.rowProps(name)}>
            <div {...grid.cellProps}>
              <input
                type="checkbox"
                aria-label={`Done ${name}`}
                {...grid.controlProps(name, 0)}
                onChange={() => onToggle?.(name)}
              />
            </div>
            {controls.map((control, index) => {
              const label = `${control} ${name}`;
              const props = { "aria-label": label, ...grid.controlProps(name, index + 1) };
              return (
                <div key={control} {...grid.cellProps}>
                  {control === "Note" ? (
                    <input {...props} defaultValue="text" />
                  ) : control === "Level" ? (
                    <input type="range" {...props} />
                  ) : (
                    <button
                      type="button"
                      {...props}
                      onClick={() => onPress?.(label)}
                      onKeyDown={onControlKeyDown}
                    >
                      {control}
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        ))}
      </div>
      <button type="button">Outside</button>
    </>
  );
}

/** A list whose rows disappear when they are completed. */
function CompletingList({ onToggle }: { onToggle: (name: string) => void }) {
  const [rows, setRows] = useState(allRows);
  const complete = (name: string) => {
    onToggle(name);
    setRows((current) => current.filter((row) => row.name !== name));
  };
  return <TestList rows={rows} onToggle={complete} />;
}

const control = (label: string) => screen.getByLabelText(label);
const quickAdd = () => control("Quick add");
const outside = () => screen.getByRole("button", { name: "Outside" });

function tabStops() {
  return [...screen.getByRole("grid").querySelectorAll("[tabindex='0']")];
}

function expectTabStop(label: string) {
  expect(tabStops()).toEqual([control(label)]);
}

/** Focus is on the control, and it is the grid's only tab stop. */
function expectFocusOn(label: string) {
  expect(control(label)).toHaveFocus();
  expectTabStop(label);
}

function setup(rows = allRows, props: Omit<TestListProps, "rows"> = {}) {
  const user = userEvent.setup();
  // Strict, as in main.tsx: effects run twice on mount.
  const { rerender } = render(<TestList rows={rows} {...props} />, { wrapper: StrictMode });
  return {
    user,
    show: (next: Row[]) => rerender(<TestList rows={next} {...props} />),
    /** Presses each key in turn and checks where focus is after it. */
    async walk(steps: [key: string, label: string][]) {
      for (const [key, label] of steps) {
        await user.keyboard(`{${key}}`);
        expectFocusOn(label);
      }
    },
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("useRowGrid", () => {
  it("is one Tab stop, starting on the first row's first control", async () => {
    const { user } = setup();
    expectTabStop("Done Alpha");

    await user.click(quickAdd());
    await user.tab();
    expectFocusOn("Done Alpha");
    await user.tab();
    expect(outside()).toHaveFocus();
    expectTabStop("Done Alpha");
    await user.tab({ shift: true });
    expectFocusOn("Done Alpha");
    await user.tab({ shift: true });
    expect(quickAdd()).toHaveFocus();
  });

  it("is entered again on the control that was left", async () => {
    const { user, walk } = setup();
    await user.click(control("Done Alpha"));
    await walk([
      ["ArrowDown", "Done Bravo"],
      ["ArrowRight", "Open Bravo"],
    ]);
    await user.tab();
    await user.tab({ shift: true });
    expectFocusOn("Open Bravo");
  });

  it("moves with the arrow keys and stops at each edge", async () => {
    const { user, walk } = setup([alpha, bravo]);
    await user.click(control("Done Alpha"));
    await walk([
      ["ArrowUp", "Done Alpha"],
      ["ArrowLeft", "Done Alpha"],
      ["ArrowRight", "Open Alpha"],
      ["ArrowRight", "Move Alpha"],
      ["ArrowRight", "Move Alpha"],
      ["ArrowDown", "Move Bravo"],
      ["ArrowDown", "Move Bravo"],
      ["ArrowLeft", "Open Bravo"],
      ["ArrowUp", "Open Alpha"],
    ]);
  });

  it("goes to the first and last row with Home and End, keeping the column", async () => {
    const { user, walk } = setup();
    await user.click(control("Move Bravo"));
    await walk([
      ["End", "Move Delta"],
      ["End", "Move Delta"],
      ["Home", "Move Alpha"],
      ["Home", "Move Alpha"],
    ]);
  });

  it("uses a short row's last control and returns to the column after it", async () => {
    const { user, walk } = setup();
    await user.click(control("Move Bravo"));
    await walk([
      ["ArrowDown", "Open Short"],
      ["ArrowDown", "Move Delta"],
      ["ArrowUp", "Open Short"],
      ["ArrowLeft", "Done Short"],
      ["ArrowUp", "Done Bravo"],
    ]);
  });

  it("toggles a checkbox with Enter and with Space", async () => {
    const { user } = setup();
    await user.tab();
    await user.tab();
    await user.keyboard("{Enter}");
    expect(control("Done Alpha")).toBeChecked();
    await user.keyboard(" ");
    expect(control("Done Alpha")).not.toBeChecked();
    expectFocusOn("Done Alpha");
  });

  it("toggles a checkbox once while Enter is held", async () => {
    const onToggle = vi.fn();
    const { user } = setup(allRows, { onToggle });
    await user.click(quickAdd());
    await user.tab();
    await user.keyboard("{Enter>3/}");
    expect(onToggle.mock.calls).toEqual([["Alpha"]]);
    expect(control("Done Alpha")).toBeChecked();
    expectFocusOn("Done Alpha");
  });

  it("completes only the focused row while Enter is held", async () => {
    const onToggle = vi.fn();
    const user = userEvent.setup();
    render(<CompletingList onToggle={onToggle} />, { wrapper: StrictMode });
    await user.click(quickAdd());
    await user.tab();
    await user.keyboard("{Enter>3/}");
    expect(onToggle.mock.calls).toEqual([["Alpha"]]);
    expect(screen.queryByLabelText("Done Alpha")).not.toBeInTheDocument();
    expect(screen.getAllByRole("row")).toHaveLength(allRows.length - 1);
    expectFocusOn("Done Bravo");
    expect(control("Done Bravo")).not.toBeChecked();
  });

  it("presses a button once per Enter or Space", async () => {
    const onPress = vi.fn();
    const { user } = setup(allRows, { onPress });
    await user.tab();
    await user.tab();
    await user.keyboard("{ArrowRight}{Enter}");
    expect(onPress.mock.calls).toEqual([["Open Alpha"]]);
    await user.keyboard(" ");
    expect(onPress).toHaveBeenCalledTimes(2);
    expectFocusOn("Open Alpha");
  });

  it("prevents the default of the keys it acts on, also at an edge", () => {
    setup();
    control("Done Alpha").focus();
    for (const key of ["ArrowUp", "ArrowLeft", "Home", "Enter"]) {
      const event = createEvent.keyDown(control("Done Alpha"), { key });
      fireEvent(control("Done Alpha"), event);
      expect(event.defaultPrevented, key).toBe(true);
    }
    expectFocusOn("Done Alpha");
  });

  it("leaves modifier combinations and every other key alone", async () => {
    const { user } = setup();
    await user.click(control("Open Bravo"));
    const acted = ["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Home", "End", "Enter"];
    const modifiers = ["altKey", "ctrlKey", "metaKey", "shiftKey"];
    const ignored = [
      ...modifiers.flatMap((modifier) => acted.map((key) => ({ key, [modifier]: true }))),
      ...["j", "k", "?", "Escape", "PageDown", "Tab"].map((key) => ({ key })),
      { key: "k", ctrlKey: true },
    ];
    for (const init of ignored) {
      const event = createEvent.keyDown(control("Open Bravo"), init);
      fireEvent(control("Open Bravo"), event);
      expect(event.defaultPrevented, JSON.stringify(init)).toBe(false);
      expectFocusOn("Open Bravo");
    }
  });

  it("lets a control keep a key for itself", async () => {
    const { user, walk } = setup(allRows, {
      onControlKeyDown: (event) => {
        if (event.key === "ArrowDown") {
          event.preventDefault();
        }
      },
    });
    await user.click(control("Open Bravo"));
    await walk([
      ["ArrowDown", "Open Bravo"],
      ["ArrowUp", "Open Alpha"],
    ]);
  });

  it("leaves the keys of a text field alone", async () => {
    const { user, walk } = setup([alpha, { name: "Bravo", controls: ["Note"] }, delta]);
    await user.click(control("Note Bravo"));
    await walk([
      ["Home", "Note Bravo"],
      ["ArrowRight", "Note Bravo"],
      ["ArrowDown", "Note Bravo"],
    ]);
    await user.keyboard("x");
    expect(control("Note Bravo")).toHaveValue("txext");
  });

  it("leaves a slider's arrow keys to the slider", async () => {
    const { user, walk } = setup([alpha, { name: "Bravo", controls: ["Level"] }, delta]);
    await user.click(control("Level Bravo"));
    await walk([
      ["ArrowLeft", "Level Bravo"],
      ["ArrowDown", "Level Bravo"],
    ]);
  });

  it("ignores keys pressed outside the grid", async () => {
    const { user } = setup();
    await user.click(outside());
    await user.keyboard("{ArrowDown}{End}{ArrowRight}");
    expect(outside()).toHaveFocus();
    expectTabStop("Done Alpha");
  });

  it("makes a clicked control the tab stop and its column the one to keep", async () => {
    const { user, walk } = setup();
    await user.click(control("Open Delta"));
    expectFocusOn("Open Delta");
    await walk([["Home", "Open Alpha"]]);
  });

  describe("when the focused row disappears", () => {
    it.each<[name: string, start: string, left: Row[], expected: string]>([
      ["the next row", "Open Bravo", [alpha, short, delta], "Open Short"],
      ["the previous row after the last one", "Move Delta", [alpha, bravo], "Move Bravo"],
      ["the next row still there", "Open Alpha", [delta], "Open Delta"],
      ["the nearest earlier row still there", "Open Short", [alpha, bravo], "Open Bravo"],
      ["a short row's last control", "Move Bravo", [alpha, short], "Open Short"],
      ["the first row of a new set", "Open Bravo", [{ ...alpha, name: "New" }], "Open New"],
    ])("moves focus to %s", async (_name, start, left, expected) => {
      const { user, show } = setup();
      await user.click(control(start));
      show(left);
      expectFocusOn(expected);
    });

    it("still remembers the column after landing on a short row", async () => {
      const { user, show, walk } = setup();
      await user.click(control("Move Bravo"));
      show([alpha, short, delta]);
      expectFocusOn("Open Short");
      await walk([["ArrowDown", "Move Delta"]]);
    });

    it("moves focus again when the next row disappears too", async () => {
      const { user, show } = setup();
      await user.click(control("Done Alpha"));
      show([bravo, short, delta]);
      expectFocusOn("Done Bravo");
      show([short, delta]);
      expectFocusOn("Done Short");
    });

    it("moves focus to the fallback when no row is left, and starts over later", async () => {
      const { user, show } = setup([bravo]);
      await user.click(control("Move Bravo"));
      show([]);
      expect(quickAdd()).toHaveFocus();
      expect(tabStops()).toEqual([]);

      show([alpha, delta]);
      expect(quickAdd()).toHaveFocus();
      expectTabStop("Done Alpha");
    });

    it("moves only the tab stop when focus is elsewhere", async () => {
      const { user, show } = setup();
      await user.click(control("Open Bravo"));
      await user.click(quickAdd());
      show([alpha, short, delta]);
      expect(quickAdd()).toHaveFocus();
      expectTabStop("Open Short");

      show([]);
      expect(quickAdd()).toHaveFocus();
    });

    it("doesn't take focus that was never in the grid", () => {
      const { show } = setup();
      show([bravo]);
      expect(document.body).toHaveFocus();
      expectTabStop("Done Bravo");
    });
  });

  it("keeps focus and the tab stop when another row disappears", async () => {
    const { user, show } = setup();
    await user.click(control("Open Bravo"));
    show([bravo, delta]);
    expectFocusOn("Open Bravo");
  });

  it("moves to the row's last control when the focused control disappears", async () => {
    const { user, show } = setup([alpha, bravo]);
    await user.click(control("Move Bravo"));
    show([alpha, { name: "Bravo", controls: ["Open"] }]);
    expectFocusOn("Open Bravo");

    await user.click(outside());
    show([alpha, { name: "Bravo", controls: [] }]);
    expect(outside()).toHaveFocus();
    expectTabStop("Done Bravo");
  });

  describe("scrolling", () => {
    const original = Object.getOwnPropertyDescriptor(Element.prototype, "scrollIntoView");

    afterEach(() => {
      if (original) {
        Object.defineProperty(Element.prototype, "scrollIntoView", original);
      } else {
        Reflect.deleteProperty(Element.prototype, "scrollIntoView");
      }
    });

    it("keeps the focused row in view when focus moves and when the row moves", async () => {
      const scroll = vi.fn();
      Element.prototype.scrollIntoView = scroll;
      const { user, show } = setup();
      await user.click(control("Open Alpha"));
      expect(scroll).not.toHaveBeenCalled();

      await user.keyboard("{ArrowDown}");
      const bravoRow = control("Open Bravo").closest("[role='row']");
      expect(scroll.mock.calls).toEqual([[{ block: "nearest" }]]);
      expect(scroll.mock.contexts).toEqual([bravoRow]);

      show([alpha, short, delta, bravo]);
      expectFocusOn("Open Bravo");
      expect(scroll).toHaveBeenCalledTimes(2);
      expect(scroll).toHaveBeenLastCalledWith({ block: "nearest" });
      expect(scroll.mock.contexts[1]).toBe(bravoRow);

      show([alpha, short, delta, bravo]);
      expect(scroll).toHaveBeenCalledTimes(2);
    });
  });

  it("exposes a named grid, its rows and its controls", () => {
    setup();
    const grid = screen.getByRole("grid", { name: "Test rows" });
    const rows = within(grid).getAllByRole("row");
    expect(rows).toHaveLength(allRows.length);
    const controls = [...grid.querySelectorAll<HTMLElement>("input, button")];
    expect(controls).toHaveLength(11);
    for (const item of controls) {
      expect(item).toHaveAccessibleName();
      expect(item.closest("[role='gridcell']")?.closest("[role='row']")).not.toBeNull();
    }
    expect(within(grid).getAllByRole("gridcell")).toHaveLength(controls.length);
  });

  it("listens to nothing outside the grid", () => {
    expect(source).toContain("export function useRowGrid");
    expect(source).not.toContain("addEventListener");
  });
});
