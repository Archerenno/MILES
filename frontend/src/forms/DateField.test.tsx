import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { DateField } from "./fields";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function Controlled({ onChange }: { onChange: (value: string) => void }) {
  const [value, setValue] = useState("2030-04-01");
  return (
    <DateField
      label="Due"
      value={value}
      onChange={(next) => {
        setValue(next);
        onChange(next);
      }}
    />
  );
}

describe("DateField", () => {
  it("is a labelled date input showing its value", () => {
    render(<DateField label="Due" value="2030-04-01" onChange={() => {}} />);

    const input = screen.getByLabelText("Due");
    expect(input).toHaveAttribute("type", "date");
    expect(input).toHaveClass("field-control");
    expect(input).toHaveValue("2030-04-01");
    expect(input).not.toHaveAttribute("aria-invalid");
  });

  it("ties its error line to the input", () => {
    render(<DateField label="Due" value="" error="Pick a later date." onChange={() => {}} />);

    const input = screen.getByLabelText("Due");
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(input).toHaveAccessibleDescription("Pick a later date.");
  });

  it("hands over the string, or empty, without ever making a Date", () => {
    const onChange = vi.fn();
    render(<Controlled onChange={onChange} />);
    const input = screen.getByLabelText("Due");
    const asDate = vi.spyOn(HTMLInputElement.prototype, "valueAsDate", "get");
    // Only reading the clock is allowed, which React does.
    vi.stubGlobal(
      "Date",
      class extends Date {
        constructor(...args: []) {
          if (args.length > 0) throw new Error("a date string went through Date");
          super();
        }
        static parse(): number {
          throw new Error("a date string went through Date");
        }
      },
    );

    fireEvent.change(input, { target: { value: "2030-12-31" } });
    expect(onChange).toHaveBeenLastCalledWith("2030-12-31");
    expect(input).toHaveValue("2030-12-31");

    fireEvent.change(input, { target: { value: "" } });
    expect(onChange).toHaveBeenLastCalledWith("");
    expect(input).toHaveValue("");
    expect(asDate).not.toHaveBeenCalled();
  });

  it("passes the input's own limits and ref through", () => {
    const ref = { current: null as HTMLInputElement | null };
    render(
      <DateField label="Due" value="" min="2030-01-01" max="2030-12-31" ref={ref} onChange={() => {}} />,
    );

    const input = screen.getByLabelText("Due");
    expect(input).toHaveAttribute("min", "2030-01-01");
    expect(input).toHaveAttribute("max", "2030-12-31");
    expect(ref.current).toBe(input);
  });
});
