import { createEvent, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createRef, type ReactNode, useState } from "react";
import { describe, expect, it, vi } from "vitest";

import { Checkbox, NumberField, SelectField, TextArea, TextField } from "./fields";

const rooms = [
  { value: "kitchen", label: "Kitchen" },
  { value: "hallway", label: "Hallway" },
];

const ignore = () => {};

/** Holds the value, as a page does, and reports each change. */
function Stateful<T>({
  initial,
  onChange,
  children,
}: {
  initial: T;
  onChange: (value: T) => void;
  children: (value: T, onChange: (value: T) => void) => ReactNode;
}) {
  const [value, setValue] = useState(initial);
  return children(value, (changed) => {
    onChange(changed);
    setValue(changed);
  });
}

const parts: {
  part: string;
  role: string;
  show: (props: { label: string; error?: string }) => ReactNode;
}[] = [
  {
    part: "TextField",
    role: "textbox",
    show: (props) => <TextField {...props} value="" onChange={ignore} />,
  },
  {
    part: "TextArea",
    role: "textbox",
    show: (props) => <TextArea {...props} value="" onChange={ignore} />,
  },
  {
    part: "NumberField",
    role: "spinbutton",
    show: (props) => <NumberField {...props} value={null} onChange={ignore} />,
  },
  {
    part: "SelectField",
    role: "combobox",
    show: (props) => <SelectField {...props} options={rooms} value="kitchen" onChange={ignore} />,
  },
  {
    part: "Checkbox",
    role: "checkbox",
    show: (props) => <Checkbox {...props} checked={false} onChange={ignore} />,
  },
];

describe.each(parts)("$part", ({ role, show }) => {
  it("is found by its visible label", () => {
    render(show({ label: "Sample label" }));

    expect(screen.getByText("Sample label")).toBeVisible();
    expect(screen.getByLabelText("Sample label")).toBe(
      screen.getByRole(role, { name: "Sample label" }),
    );
  });

  it("ties an error to the control, in a live region that was already there", () => {
    const { container, rerender } = render(show({ label: "Sample label" }));
    const control = screen.getByLabelText("Sample label");
    const line = container.querySelector("[aria-live]");

    expect(control).toBeValid();
    expect(control).not.toHaveAccessibleDescription();
    expect(line).toBeEmptyDOMElement();
    expect(line).toHaveAttribute("aria-live", "polite");

    rerender(show({ label: "Sample label", error: "Sample error" }));

    expect(control).toBeInvalid();
    expect(control).toHaveAttribute("aria-invalid", "true");
    expect(control).toHaveAccessibleDescription("Sample error");
    expect(container.querySelector("[aria-live]")).toBe(line);
    expect(line).toHaveTextContent("Sample error");
  });

  it("gets its own id when two have the same label", () => {
    render(
      <>
        {show({ label: "Same label" })}
        {show({ label: "Same label" })}
      </>,
    );

    const [first, second] = screen.getAllByLabelText("Same label");
    expect(first).not.toBe(second);
    expect(first?.id).not.toBe(second?.id);
  });
});

describe("values", () => {
  it("gives typed text from a text field and a text area", async () => {
    const user = userEvent.setup();
    const onName = vi.fn();
    const onNotes = vi.fn();
    render(
      <>
        <Stateful initial="" onChange={onName}>
          {(value, onChange) => <TextField label="Name" value={value} onChange={onChange} />}
        </Stateful>
        <Stateful initial="" onChange={onNotes}>
          {(value, onChange) => <TextArea label="Notes" value={value} onChange={onChange} />}
        </Stateful>
      </>,
    );

    await user.tab();
    await user.keyboard("Kitchen");
    await user.tab();
    await user.keyboard("Sweep{Enter}Dust");

    expect(onName).toHaveBeenLastCalledWith("Kitchen");
    expect(onNotes).toHaveBeenLastCalledWith("Sweep\nDust");
  });

  it("gives a number from a number field, and null when it's cleared", async () => {
    const user = userEvent.setup();
    const onMinutes = vi.fn();
    render(
      <Stateful<number | null> initial={null} onChange={onMinutes}>
        {(value, onChange) => <NumberField label="Minutes" value={value} onChange={onChange} />}
      </Stateful>,
    );

    await user.tab();
    await user.keyboard("25");
    expect(onMinutes).toHaveBeenLastCalledWith(25);
    expect(screen.getByLabelText("Minutes")).toHaveValue(25);

    await user.keyboard("{Backspace}{Backspace}");
    expect(onMinutes).toHaveBeenLastCalledWith(null);
    expect(screen.getByLabelText("Minutes")).toHaveValue(null);
  });

  it("doesn't let the wheel step a focused number field, and scrolls the page otherwise", async () => {
    const user = userEvent.setup();
    const ref = createRef<HTMLInputElement>();
    render(<NumberField ref={ref} label="Minutes" value={15} onChange={ignore} />);
    const control = screen.getByLabelText("Minutes");
    expect(ref.current).toBe(control);

    // jsdom doesn't step numbers on wheel, so this checks that the browser is told not to.
    const unfocused = createEvent.wheel(control, { deltaY: 10 });
    fireEvent(control, unfocused);
    expect(unfocused.defaultPrevented).toBe(false);

    await user.tab();
    const focused = createEvent.wheel(control, { deltaY: 10 });
    fireEvent(control, focused);
    expect(focused.defaultPrevented).toBe(true);
    expect(control).toHaveFocus();
  });

  it("gives the chosen option's value from a select", async () => {
    const user = userEvent.setup();
    const onRoom = vi.fn();
    render(<SelectField label="Room" options={rooms} value="kitchen" onChange={onRoom} />);
    expect(screen.getByLabelText("Room")).toHaveDisplayValue("Kitchen");

    // jsdom has no keyboard handling for a native select.
    await user.selectOptions(screen.getByLabelText("Room"), "Hallway");

    expect(onRoom).toHaveBeenCalledExactlyOnceWith("hallway");
  });

  it("toggles a checkbox with Space", async () => {
    const user = userEvent.setup();
    const onDone = vi.fn();
    render(
      <Stateful initial={false} onChange={onDone}>
        {(checked, onChange) => <Checkbox label="Done" checked={checked} onChange={onChange} />}
      </Stateful>,
    );

    await user.tab();
    await user.keyboard(" ");
    expect(onDone).toHaveBeenLastCalledWith(true);
    expect(screen.getByLabelText("Done")).toBeChecked();

    await user.keyboard(" ");
    expect(onDone).toHaveBeenLastCalledWith(false);
  });
});

describe("native attributes", () => {
  it("reach the control, and so does a ref", () => {
    const ref = createRef<HTMLInputElement>();
    render(
      <TextField
        ref={ref}
        label="Name"
        placeholder="Sample name"
        disabled
        value=""
        onChange={ignore}
      />,
    );

    const control = screen.getByLabelText("Name");
    expect(ref.current).toBe(control);
    expect(control).toBeDisabled();
    expect(control).toHaveAttribute("placeholder", "Sample name");
  });

  it("keep text out of the browser's form history unless told otherwise", () => {
    render(
      <>
        <TextField label="Private" value="" onChange={ignore} />
        <TextField label="Remembered" autoComplete="on" value="" onChange={ignore} />
      </>,
    );

    expect(screen.getByLabelText("Private")).toHaveAttribute("autocomplete", "off");
    expect(screen.getByLabelText("Remembered")).toHaveAttribute("autocomplete", "on");
  });
});

// styles.css styles `.field` for a page's own labelled field, which would restyle these parts.
it("no part takes the class of a page's own field", () => {
  const { container } = render(
    <>
      <TextField label="Name" value="" onChange={ignore} />
      <TextArea label="Notes" value="" onChange={ignore} />
      <NumberField label="Minutes" value={null} onChange={ignore} />
      <SelectField label="Room" options={rooms} value="kitchen" onChange={ignore} />
      <Checkbox label="Done" checked={false} onChange={ignore} />
    </>,
  );

  expect(container.querySelector(".field")).toBeNull();
});
