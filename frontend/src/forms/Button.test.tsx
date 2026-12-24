import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { Button } from "./Button";

describe("Button", () => {
  it("doesn't submit a form unless told to", () => {
    render(
      <>
        <Button>Cancel</Button>
        <Button type="submit">Save</Button>
      </>,
    );

    expect(screen.getByRole("button", { name: "Cancel" })).toHaveAttribute("type", "button");
    expect(screen.getByRole("button", { name: "Save" })).toHaveAttribute("type", "submit");
  });

  it("marks its variant and size for the stylesheet", () => {
    render(
      <>
        <Button>Cancel</Button>
        <Button variant="main" size="small">
          Save
        </Button>
      </>,
    );

    const cancel = screen.getByRole("button", { name: "Cancel" });
    expect(cancel).toHaveAttribute("data-variant", "other");
    expect(cancel).toHaveAttribute("data-size", "normal");
    const save = screen.getByRole("button", { name: "Save" });
    expect(save).toHaveAttribute("data-variant", "main");
    expect(save).toHaveAttribute("data-size", "small");
  });

  it("works with Enter and Space, and is skipped when disabled", async () => {
    const user = userEvent.setup();
    const onSave = vi.fn();
    const onDisabled = vi.fn();
    render(
      <>
        <Button disabled onClick={onDisabled}>
          Not available
        </Button>
        <Button onClick={onSave}>Save</Button>
      </>,
    );

    await user.tab();
    expect(screen.getByRole("button", { name: "Save" })).toHaveFocus();
    await user.keyboard("{Enter}");
    await user.keyboard(" ");

    expect(onSave).toHaveBeenCalledTimes(2);
    expect(onDisabled).not.toHaveBeenCalled();
  });
});
