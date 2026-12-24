import { afterEach, describe, expect, it } from "vitest";

import { formatShortcut, matchesShortcut, shortcutClashes, shouldIgnoreKey } from "./shortcuts";

/** A real key event, as a listener on `document` gets it from the element in `html`. */
function press(html: string, init: KeyboardEventInit = {}): KeyboardEvent {
  document.body.innerHTML = html;
  const target = document.body.querySelector("[data-target]") ?? document.body;
  const event = new KeyboardEvent("keydown", {
    key: "1",
    bubbles: true,
    cancelable: true,
    ...init,
  });
  target.dispatchEvent(event);
  return event;
}

afterEach(() => {
  document.body.innerHTML = "";
});

describe("shouldIgnoreKey", () => {
  it.each([
    ["a text input", '<input data-target type="text">'],
    ["an input without a type", "<input data-target>"],
    ["a date input", '<input data-target type="date">'],
    ["a time input", '<input data-target type="time">'],
    ["a number input", '<input data-target type="number">'],
    ["a textarea", "<textarea data-target></textarea>"],
    ["a select", "<select data-target><option>Alpha</option></select>"],
    ["an editable element", "<div data-target contenteditable></div>"],
    ["an element inside an editable one", '<div contenteditable="true"><b data-target>x</b></div>'],
  ])("is true for %s", (_name, html) => {
    expect(shouldIgnoreKey(press(html))).toBe(true);
  });

  it.each(["ctrlKey", "altKey", "metaKey"])("is true while %s is held", (modifier) => {
    expect(shouldIgnoreKey(press("", { [modifier]: true }))).toBe(true);
  });

  it.each([
    ["the body", ""],
    ["a button", "<button data-target>Alpha</button>"],
    ["a link", '<a data-target href="/">Alpha</a>'],
    ["a radio", '<input data-target type="radio">'],
    ["a checkbox", '<input data-target type="checkbox">'],
    ["an element that isn't editable", '<div data-target contenteditable="false"></div>'],
  ])("is false for %s", (_name, html) => {
    expect(shouldIgnoreKey(press(html))).toBe(false);
  });

  it("is false while only Shift is held", () => {
    expect(shouldIgnoreKey(press("", { shiftKey: true }))).toBe(false);
  });

  it("is false for a target that isn't an element", () => {
    const key = { key: "1", ctrlKey: false, altKey: false, metaKey: false };
    expect(shouldIgnoreKey({ ...key, target: null })).toBe(false);
    expect(shouldIgnoreKey({ ...key, target: document })).toBe(false);
  });
});

describe("matchesShortcut", () => {
  const letter = { key: "l" };
  const chord = { key: "k", ctrl: true };

  it.each([
    ["the letter", letter, { key: "l" }],
    ["the letter with Caps Lock", letter, { key: "L" }],
    ["a character that needs Shift", { key: "?" }, { key: "?", shiftKey: true }],
    ["Ctrl and the letter", chord, { key: "k", ctrlKey: true }],
    ["Alt and the letter", { key: "k", alt: true }, { key: "k", altKey: true }],
  ])("is true for %s", (_name, shortcut, init) => {
    expect(matchesShortcut(shortcut, press("", init))).toBe(true);
  });

  it.each([
    ["another key", letter, "", { key: "x" }],
    ["a letter with Shift", letter, "", { key: "L", shiftKey: true }],
    ["a plain key with Ctrl", letter, "", { key: "l", ctrlKey: true }],
    ["a plain key with Meta", letter, "", { key: "l", metaKey: true }],
    ["a plain key in a text field", letter, "<input data-target>", { key: "l" }],
    ["a chord without Ctrl", chord, "", { key: "k" }],
    ["AltGr for a Ctrl chord", chord, "", { key: "k", ctrlKey: true, altKey: true }],
    ["a chord with Meta too", chord, "", { key: "k", ctrlKey: true, metaKey: true }],
  ])("is false for %s", (_name, shortcut, html, init) => {
    expect(matchesShortcut(shortcut, press(html, init))).toBe(false);
  });

  it("is true for a chord typed in a text field", () => {
    const event = press("<input data-target>", { key: "k", ctrlKey: true });
    expect(matchesShortcut(chord, event)).toBe(true);
  });
});

describe("formatShortcut", () => {
  it("writes the modifiers first and the key in capitals", () => {
    expect(formatShortcut({ key: "k", ctrl: true })).toBe("Ctrl K");
    expect(formatShortcut({ key: "p", alt: true })).toBe("Alt P");
    expect(formatShortcut({ key: "?" })).toBe("?");
  });
});

describe("shortcutClashes", () => {
  const l = { key: "l" };

  it.each([
    ["two global actions", {}, {}],
    ["two actions of one section", { section: "a" }, { section: "a" }],
    ["a global action and a section's", {}, { section: "a" }],
  ])("reports %s", (_name, first, second) => {
    const actions = [
      { id: "one", shortcut: l, ...first },
      { id: "two", shortcut: { key: "l" }, ...second },
    ];
    expect(shortcutClashes(actions)).toEqual([["one", "two"]]);
  });

  it("allows one shortcut in two sections, different modifiers and no shortcut", () => {
    expect(
      shortcutClashes([
        { id: "one", shortcut: l, section: "a" },
        { id: "two", shortcut: l, section: "b" },
        { id: "three", shortcut: { key: "l", ctrl: true } },
        { id: "four" },
        { id: "five" },
      ]),
    ).toEqual([]);
  });
});
