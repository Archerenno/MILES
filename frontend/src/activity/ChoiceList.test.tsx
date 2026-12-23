import { readFileSync } from "node:fs";

import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect, useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ChoiceList } from "./ChoiceList";
import { digitHandler, type Choice } from "./keys";

const options: readonly Choice[] = [
  { value: "a", label: "Alpha" },
  { value: "b", label: "Bravo" },
  { value: "c", label: "Charlie" },
];

type Attach = "element" | "document" | "none";

/** Owns the choice and attaches the digits as the real parents do. */
function Parent({ attach, label = "Synthetic choice" }: { attach: Attach; label?: string }) {
  const [value, setValue] = useState<string | null>(null);

  useEffect(() => {
    if (attach !== "document") {
      return;
    }
    const onKeyDown = digitHandler(options, setValue);
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [attach]);

  return (
    <div onKeyDown={attach === "element" ? digitHandler(options, setValue) : undefined}>
      <button type="button">Before</button>
      <ChoiceList label={label} options={options} value={value} onChange={setValue} />
      <input aria-label="Note" />
    </div>
  );
}

const radio = (name: string) => screen.getByRole("radio", { name });
const status = () => screen.getByRole("status");

function expectNoChoice() {
  for (const item of screen.getAllByRole("radio")) {
    expect(item).not.toBeChecked();
  }
  expect(status()).toBeEmptyDOMElement();
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("ChoiceList", () => {
  it("shows a named group of numbered radios with nothing chosen", () => {
    render(<Parent attach="none" />);
    const group = within(screen.getByRole("radiogroup", { name: "Synthetic choice" }));
    expect(group.getAllByRole("radio")).toHaveLength(3);
    expect(group.getByRole("radio", { name: "1 Alpha" })).toBeInTheDocument();
    expect(group.getByRole("radio", { name: "3 Charlie" })).toBeInTheDocument();
    expectNoChoice();
  });

  it("is reached by Tab, and Space chooses the focused option", async () => {
    const user = userEvent.setup();
    render(<Parent attach="none" />);
    await user.tab();
    await user.tab();
    expect(radio("1 Alpha")).toHaveFocus();
    await user.keyboard(" ");
    expect(radio("1 Alpha")).toBeChecked();
    expect(status()).toHaveTextContent("Chosen: Alpha");
  });

  it("moves the choice with the arrow keys", async () => {
    const user = userEvent.setup();
    render(<Parent attach="none" />);
    await user.tab();
    await user.tab();
    await user.keyboard("{ArrowRight}");
    expect(radio("2 Bravo")).toBeChecked();
    expect(radio("2 Bravo")).toHaveFocus();
    await user.keyboard("{ArrowLeft}");
    expect(radio("1 Alpha")).toBeChecked();
    expect(radio("2 Bravo")).not.toBeChecked();
  });

  it("submits a surrounding form on Enter", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn((event: { preventDefault(): void }) => event.preventDefault());
    render(
      <form onSubmit={onSubmit}>
        <ChoiceList label="Synthetic choice" options={options} value="a" onChange={() => {}} />
        <button type="submit">Save</button>
      </form>,
    );
    await user.tab();
    await user.keyboard("{Enter}");
    expect(onSubmit).toHaveBeenCalledOnce();
  });

  describe.each(["element", "document"] as const)("with the digits on the %s", (attach) => {
    it("chooses by digit and leaves focus outside the group where it is", async () => {
      const user = userEvent.setup();
      render(<Parent attach={attach} />);
      await user.tab();
      await user.keyboard("2");
      expect(radio("2 Bravo")).toBeChecked();
      expect(status()).toHaveTextContent("Chosen: Bravo");
      expect(screen.getByRole("button", { name: "Before" })).toHaveFocus();
    });

    it("moves focus to the chosen option when focus is inside the group", async () => {
      const user = userEvent.setup();
      render(<Parent attach={attach} />);
      await user.tab();
      await user.tab();
      await user.keyboard("3");
      expect(radio("3 Charlie")).toBeChecked();
      expect(radio("3 Charlie")).toHaveFocus();
      await user.keyboard("{ArrowLeft}");
      expect(radio("2 Bravo")).toBeChecked();
    });

    it("ignores 0 and a digit beyond the list", async () => {
      const user = userEvent.setup();
      render(<Parent attach={attach} />);
      await user.tab();
      await user.keyboard("04");
      expectNoChoice();
    });

    it("leaves a digit typed in a text field to the field", async () => {
      const user = userEvent.setup();
      render(<Parent attach={attach} />);
      await user.tab();
      await user.tab();
      await user.tab();
      const note = screen.getByRole("textbox", { name: "Note" });
      expect(note).toHaveFocus();
      await user.keyboard("2");
      expect(note).toHaveValue("2");
      expectNoChoice();
    });
  });

  it("ignores digits when no parent attaches the handler", async () => {
    const user = userEvent.setup();
    render(<Parent attach="none" />);
    await user.tab();
    await user.keyboard("1");
    await user.tab();
    await user.keyboard("2");
    expectNoChoice();
  });

  it("chooses nothing for a value that isn't among the options", () => {
    render(
      <ChoiceList label="Synthetic choice" options={options} value="other" onChange={() => {}} />,
    );
    expectNoChoice();
  });

  it("keeps two lists on one page apart", async () => {
    const user = userEvent.setup();
    render(
      <>
        <Parent attach="element" label="First" />
        <Parent attach="element" label="Second" />
      </>,
    );
    const first = within(screen.getByRole("radiogroup", { name: "First" }));
    const second = within(screen.getByRole("radiogroup", { name: "Second" }));
    await user.tab();
    await user.keyboard("1");
    for (let stop = 0; stop < 3; stop += 1) {
      await user.tab();
    }
    await user.keyboard("2");
    expect(first.getByRole("radio", { name: "1 Alpha" })).toBeChecked();
    expect(first.getByRole("radio", { name: "2 Bravo" })).not.toBeChecked();
    expect(second.getByRole("radio", { name: "2 Bravo" })).toBeChecked();
    expect(second.getByRole("radio", { name: "1 Alpha" })).not.toBeChecked();
  });

  it("writes nothing to the console", async () => {
    const methods = ["debug", "error", "info", "log", "warn"] as const;
    const spies = methods.map((method) => vi.spyOn(console, method));
    const user = userEvent.setup();
    render(<Parent attach="element" />);
    await user.tab();
    await user.keyboard("1");
    await user.tab();
    await user.keyboard("{ArrowRight}");
    expect(radio("2 Bravo")).toBeChecked();
    for (const spy of spies) {
      expect(spy).not.toHaveBeenCalled();
    }
  });

  it("has options 44px high that wrap", () => {
    // Read from disk: vitest replaces imported stylesheets with empty ones.
    const styles = readFileSync("src/styles.css", "utf8");
    const rule = (selector: string) => styles.split(`\n${selector} {`)[1]?.split("}")[0];
    expect(rule(".choice-face")).toContain("min-height: 2.75rem;");
    expect(rule(".choice-list-options")).toContain("flex-wrap: wrap;");
  });
});
