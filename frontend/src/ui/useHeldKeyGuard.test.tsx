import { act, fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { useHeldKeyGuard } from "./useHeldKeyGuard";

function Guarded() {
  const guard = useHeldKeyGuard();
  return (
    <div {...guard}>
      <button type="button">Inside</button>
      <textarea aria-label="Text" />
    </div>
  );
}

// The dialogs and fields that use the guard are tested where they are. None has a textarea yet.
describe("useHeldKeyGuard", () => {
  it("lets a held Tab or Shift+Tab move on through, though it was first pressed elsewhere", () => {
    render(<Guarded />);
    const inside = screen.getByRole("button", { name: "Inside" });
    const held = { key: "Tab", code: "Tab", repeat: true };

    fireEvent.keyDown(document.body, { key: "Tab", code: "Tab" });
    expect(fireEvent.keyDown(inside, held)).toBe(true);
    expect(fireEvent.keyDown(inside, { ...held, shiftKey: true })).toBe(true);
  });

  it("remembers a key while focus moves inside, and forgets it when focus leaves", () => {
    render(
      <>
        <Guarded />
        <button type="button">Outside</button>
      </>,
    );
    const inside = screen.getByRole("button", { name: "Inside" });
    const text = screen.getByRole("textbox", { name: "Text" });
    const held = { key: "a", code: "KeyA", repeat: true };

    act(() => inside.focus());
    fireEvent.keyDown(inside, { key: "a", code: "KeyA" });
    act(() => text.focus());
    expect(fireEvent.keyDown(text, held)).toBe(true);

    act(() => screen.getByRole("button", { name: "Outside" }).focus());
    act(() => text.focus());
    expect(fireEvent.keyDown(text, held)).toBe(false);
  });

  it("repeats an Enter typed into a textarea, but not one that was held on the way in", () => {
    render(<Guarded />);
    const text = screen.getByRole("textbox", { name: "Text" });
    const held = { key: "Enter", code: "Enter", repeat: true };

    expect(fireEvent.keyDown(text, held)).toBe(false);
    fireEvent.keyDown(text, { key: "Enter", code: "Enter" });
    expect(fireEvent.keyDown(text, held)).toBe(true);
  });
});
