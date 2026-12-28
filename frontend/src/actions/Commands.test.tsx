import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import { sections as realSections, type Section } from "../sections/registry";
import { standInForModalDialogs } from "../test-dialogs";
import { actions as realActions, allActions, type Action } from "./registry";
import { shortcutClashes } from "./shortcuts";

const sections: readonly Section[] = [
  { id: "start", label: "Start", path: "/", component: () => <h1>Start</h1> },
  {
    id: "notes",
    label: "Notes",
    path: "/notes",
    component: () => (
      <>
        <h1>Notes page</h1>
        <input aria-label="Scratch" />
        <button type="button">Elsewhere</button>
      </>
    ),
  },
];

const run = vi.fn();
const inNotes = vi.fn();
const synthetic: readonly Action[] = [
  ...realActions,
  { id: "synthetic", label: "Frobnicate", shortcut: { key: "f" }, run },
  { id: "noted", label: "Sharpen pencil", shortcut: { key: "j" }, section: "notes", run: inNotes },
  { id: "chorded", label: "Polish", shortcut: { key: "p", alt: true }, run },
];

let restoreDialogs: () => void;

beforeEach(() => {
  restoreDialogs = standInForModalDialogs();
  run.mockReset();
  inNotes.mockReset();
  // The shell posts section opens. No test may make a real request.
  vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>(() => {})));
});

afterEach(() => {
  restoreDialogs();
  vi.unstubAllGlobals();
});

function renderApp(path = "/", actions = synthetic, list = sections) {
  const user = userEvent.setup();
  render(
    <StrictMode>
      <MemoryRouter initialEntries={[path]}>
        <App sections={list} actions={actions} />
      </MemoryRouter>
    </StrictMode>,
  );
  return user;
}

const palette = () => screen.queryByRole("dialog", { name: "Command palette" });
const help = () => screen.queryByRole("dialog", { name: "Keyboard shortcuts" });
const field = () => screen.getByRole("combobox", { name: "Search actions" });
const options = () => screen.queryAllByRole("option").map((option) => option.textContent);
const selected = () => screen.getByRole("option", { selected: true });
const heading = () => screen.getByRole("heading", { level: 1 });
const commandLine = () => screen.getByRole("button", { name: "Command palette" });

describe("command palette", () => {
  it.each(sections)("goes to $label with Ctrl+K, a few letters and Enter", async (section) => {
    const user = renderApp(section.path === "/" ? "/notes" : "/");
    await user.keyboard("{Control>}k{/Control}");
    expect(field()).toHaveFocus();
    await user.keyboard(`${section.label.slice(0, 3).toLowerCase()}{Enter}`);
    expect(palette()).not.toBeInTheDocument();
    expect(heading()).toHaveTextContent(section.id === "start" ? "Start" : "Notes page");
  });

  it("lists sections and actions with their shortcuts, without its own opener", async () => {
    const user = renderApp();
    await user.keyboard("{Control>}k{/Control}");
    expect(options()).toEqual([
      "Go to Start",
      "Go to Notes",
      "Log a lapseL",
      "Start or resume the timerAlt S",
      "Pause the timer for a needAlt N",
      "Pause the timer off taskAlt O",
      "Stop the timerAlt X",
      "Close the timer warningAlt W",
      "Send feedbackAlt F",
      "Show keyboard shortcuts?",
      "FrobnicateF",
      "PolishAlt P",
    ]);
  });

  it("lists the real sections and actions, with one row for Hours", async () => {
    const user = renderApp("/", realActions, realSections);
    await user.keyboard("{Control>}k{/Control}");
    expect(options()).toEqual([
      "Go to Home",
      "Go to Chat",
      "Go to Calendar",
      "Go to HoursAlt H",
      "Go to Systems",
      "Log a lapseL",
      "Start or resume the timerAlt S",
      "Pause the timer for a needAlt N",
      "Pause the timer off taskAlt O",
      "Stop the timerAlt X",
      "Close the timer warningAlt W",
      "Send feedbackAlt F",
      "Show keyboard shortcuts?",
    ]);
  });

  it("offers send feedback, and no go to feedback", async () => {
    const user = renderApp("/", realActions, realSections);
    await user.keyboard("{Control>}k{/Control}feedback");
    expect(options()).toEqual(["Send feedbackAlt F"]);
  });

  it("lists a section's action only in that section", async () => {
    const user = renderApp("/notes");
    await user.keyboard("{Control>}k{/Control}");
    expect(options()).toContain("Sharpen pencilJ");
  });

  it("moves with the arrows, wrapping, and runs the selected action", async () => {
    const user = renderApp();
    await user.keyboard("{Control>}k{/Control}");
    expect(selected()).toHaveTextContent("Go to Start");
    expect(field()).toHaveAttribute("aria-activedescendant", selected().id);
    await user.keyboard("{ArrowUp}");
    expect(selected()).toHaveTextContent("Polish");
    await user.keyboard("{ArrowDown}{ArrowDown}");
    expect(selected()).toHaveTextContent("Go to Notes");
    expect(field()).toHaveAttribute("aria-activedescendant", selected().id);
    await user.keyboard("{Enter}");
    expect(heading()).toHaveTextContent("Notes page");
  });

  it("selects the first match again after more typing", async () => {
    const user = renderApp();
    await user.keyboard("{Control>}k{/Control}{ArrowDown}{ArrowDown}go");
    expect(selected()).toHaveTextContent("Go to Start");
  });

  it("says when nothing matches, and Enter then does nothing", async () => {
    const user = renderApp();
    await user.keyboard("{Control>}k{/Control}zzz{ArrowDown}{Enter}");
    expect(options()).toEqual([]);
    expect(within(palette()!).getByRole("status")).toHaveTextContent("No matching action");
    expect(palette()).toBeInTheDocument();
  });

  it("ignores a held Enter", async () => {
    const user = renderApp();
    await user.keyboard("{Control>}k{/Control}frob");
    fireEvent.keyDown(field(), { key: "Enter", repeat: true });
    expect(run).not.toHaveBeenCalled();
  });

  it("opens once while Ctrl+K is held, and keeps every repeat from the browser", () => {
    renderApp();
    const chord = { key: "k", code: "KeyK", ctrlKey: true };

    expect(fireEvent.keyDown(document.body, chord)).toBe(false);
    fireEvent.change(field(), { target: { value: "fro" } });
    for (let repeat = 0; repeat < 3; repeat++) {
      expect(fireEvent.keyDown(field(), { ...chord, repeat: true })).toBe(false);
    }

    expect(screen.getAllByRole("dialog")).toHaveLength(1);
    expect(field()).toHaveValue("fro");
  });

  it("keeps a held chord from the browser with no dialog open, and runs nothing", () => {
    renderApp();

    expect(fireEvent.keyDown(document.body, { key: "k", ctrlKey: true, repeat: true })).toBe(false);
    expect(fireEvent.keyDown(document.body, { key: "p", altKey: true, repeat: true })).toBe(false);

    expect(palette()).not.toBeInTheDocument();
    expect(run).not.toHaveBeenCalled();
  });

  it("types nothing when Ctrl is let go before K", () => {
    renderApp();
    fireEvent.keyDown(document.body, { key: "k", code: "KeyK", ctrlKey: true });

    expect(fireEvent.keyDown(field(), { key: "k", code: "KeyK", repeat: true })).toBe(false);
  });

  it("runs an action that is clicked", async () => {
    const user = renderApp();
    await user.click(commandLine());
    await user.click(screen.getByRole("option", { name: /Frobnicate/ }));
    expect(run).toHaveBeenCalledOnce();
    expect(palette()).not.toBeInTheDocument();
  });

  it("closes on Esc and gives focus back, without running anything", async () => {
    const user = renderApp("/notes");
    const scratch = screen.getByRole("textbox", { name: "Scratch" });
    await user.click(scratch);
    await user.keyboard("{Control>}k{/Control}");
    expect(field()).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(palette()).not.toBeInTheDocument();
    expect(scratch).toHaveFocus();
  });

  it("has focus back where it was before the action runs", async () => {
    const seen: (Element | null)[] = [];
    const spy: Action = { id: "spy", label: "Spy", run: () => seen.push(document.activeElement) };
    const user = renderApp("/notes", [...realActions, spy]);
    const elsewhere = screen.getByRole("button", { name: "Elsewhere" });
    await user.click(elsewhere);
    await user.keyboard("{Control>}k{/Control}spy{Enter}");
    expect(seen).toEqual([elsewhere]);
    expect(elsewhere).toHaveFocus();
  });

  it("opens from the command line, on every screen", async () => {
    const user = renderApp("/no-such-page");
    await user.click(commandLine());
    expect(palette()).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(commandLine()).toHaveFocus();
  });

  it("opens the shortcut help, and focus returns after that too", async () => {
    const user = renderApp("/notes");
    const elsewhere = screen.getByRole("button", { name: "Elsewhere" });
    await user.click(elsewhere);
    await user.keyboard("{Control>}k{/Control}help{Enter}");
    expect(palette()).not.toBeInTheDocument();
    expect(help()).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(help()).not.toBeInTheDocument();
    expect(elsewhere).toHaveFocus();
  });
});

describe("shortcuts", () => {
  it("runs and lists a synthetic action added as one entry", async () => {
    const user = renderApp();
    await user.keyboard("f");
    expect(run).toHaveBeenCalledOnce();
    await user.keyboard("{Alt>}p{/Alt}");
    expect(run).toHaveBeenCalledTimes(2);
    await user.keyboard("?");
    const rows = within(help()!).getAllByRole("listitem");
    expect(rows.map((row) => row.textContent)).toEqual([
      "Log a lapseL",
      "Start or resume the timerAlt S",
      "Pause the timer for a needAlt N",
      "Pause the timer off taskAlt O",
      "Stop the timerAlt X",
      "Close the timer warningAlt W",
      "Send feedbackAlt F",
      "Open the command paletteCtrl K",
      "Show keyboard shortcuts?",
      "FrobnicateF",
      "PolishAlt P",
    ]);
  });

  it("closes the help with its button", async () => {
    const user = renderApp();
    await user.keyboard("?");
    await user.click(within(help()!).getByRole("button", { name: /Close/ }));
    expect(help()).not.toBeInTheDocument();
  });

  it("does nothing outside the section, and works inside it", async () => {
    const user = renderApp();
    await user.keyboard("j?");
    expect(inNotes).not.toHaveBeenCalled();
    expect(help()).not.toHaveTextContent("Sharpen pencil");
    await user.keyboard("{Escape}{Control>}k{/Control}notes{Enter}");
    await user.keyboard("j");
    expect(inNotes).toHaveBeenCalledOnce();
    await user.keyboard("?");
    expect(help()).toHaveTextContent("Sharpen pencil");
  });

  it("ignores plain keys, but not chords, while typing", async () => {
    const user = renderApp("/notes");
    const scratch = screen.getByRole("textbox", { name: "Scratch" });
    await user.type(scratch, "fj?l");
    expect(scratch).toHaveValue("fj?l");
    expect(run).not.toHaveBeenCalled();
    expect(inNotes).not.toHaveBeenCalled();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await user.keyboard("{Control>}k{/Control}");
    expect(palette()).toBeInTheDocument();
  });

  it("consumes a key it uses, and leaves a held or already used one alone", () => {
    renderApp();
    expect(fireEvent.keyDown(document.body, { key: "f", repeat: true })).toBe(true);
    const used = (event: Event) => event.preventDefault();
    document.addEventListener("keydown", used);
    fireEvent.keyDown(document.body, { key: "f" });
    document.removeEventListener("keydown", used);
    expect(run).not.toHaveBeenCalled();
    expect(fireEvent.keyDown(document.body, { key: "f" })).toBe(false);
    expect(run).toHaveBeenCalledOnce();
  });

  it("runs nothing behind a modal dialog, but still keeps Ctrl+K from the browser", async () => {
    const user = renderApp();
    await user.click(screen.getByRole("button", { name: "Log a lapse" }));
    expect(fireEvent.keyDown(document.body, { key: "k", ctrlKey: true })).toBe(false);
    expect(fireEvent.keyDown(document.body, { key: "f" })).toBe(true);
    expect(palette()).not.toBeInTheDocument();
    expect(run).not.toHaveBeenCalled();
  });

  it("opens the lapse log with L, and returns focus afterwards", async () => {
    const user = renderApp("/notes");
    const elsewhere = screen.getByRole("button", { name: "Elsewhere" });
    await user.click(elsewhere);
    await user.keyboard("l");
    expect(screen.getByRole("dialog", { name: "Log a lapse" })).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(elsewhere).toHaveFocus();
  });

  it("opens the lapse log from the palette", async () => {
    const user = renderApp();
    await user.keyboard("{Control>}k{/Control}lapse{Enter}");
    expect(screen.getByRole("dialog", { name: "Log a lapse" })).toBeInTheDocument();
  });

  it("returns focus to the lapse button when L was pressed with nothing focused", async () => {
    const user = renderApp();
    act(() => (document.activeElement as HTMLElement).blur());
    await user.keyboard("l");
    await user.keyboard("{Escape}");
    expect(screen.getByRole("button", { name: "Log a lapse" })).toHaveFocus();
  });
});

describe("the action registry", () => {
  const every = allActions(realSections, realActions);

  it("has no two actions on one shortcut in the same scope", () => {
    expect(shortcutClashes(every)).toEqual([]);
  });

  it("has unique ids and only real sections", () => {
    const ids = every.map(({ id }) => id);
    expect(new Set(ids).size).toBe(ids.length);
    const known = realSections.map(({ id }) => id);
    for (const { section } of every) {
      expect([undefined, ...known]).toContain(section);
    }
  });

  it("uses no combination the browser keeps for itself", () => {
    const reserved = every.filter(
      ({ shortcut }) => shortcut?.ctrl && ["n", "t", "w"].includes(shortcut.key),
    );
    expect(reserved).toEqual([]);
  });
});
