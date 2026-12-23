import { afterEach, describe, expect, it, vi } from "vitest";

import { digitHandler, type Choice } from "./keys";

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
