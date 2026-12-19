import { afterEach, describe, expect, it, vi } from "vitest";

import { digitHandler, shouldIgnoreKey, type Choice } from "./keys";

const options: readonly Choice[] = [
  { value: "a", label: "Alpha" },
  { value: "b", label: "Bravo" },
];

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

describe("digitHandler", () => {
  it("picks the option at the digit's position and consumes the key", () => {
    const onPick = vi.fn();
    const event = press("", { key: "2" });
    digitHandler(options, onPick)(event);
    expect(onPick).toHaveBeenCalledExactlyOnceWith("b");
    expect(event.defaultPrevented).toBe(true);
  });

  it.each([
    ["0", "", { key: "0" }],
    ["a digit beyond the list", "", { key: "3" }],
    ["a letter", "", { key: "a" }],
    ["a named key", "", { key: "Enter" }],
    ["a digit with Ctrl", "", { key: "1", ctrlKey: true }],
    ["a digit in a text field", "<input data-target>", { key: "1" }],
  ])("leaves %s alone", (_name, html, init) => {
    const onPick = vi.fn();
    const event = press(html, init);
    digitHandler(options, onPick)(event);
    expect(onPick).not.toHaveBeenCalled();
    expect(event.defaultPrevented).toBe(false);
  });
});
