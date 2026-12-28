import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { FormsPreview } from "./FormsPreview";

describe("FormsPreview", () => {
  it("shows every part", () => {
    render(<FormsPreview />);

    expect(screen.getAllByRole("textbox").map(({ tagName }) => tagName)).toEqual(
      expect.arrayContaining(["INPUT", "TEXTAREA"]),
    );
    for (const role of ["spinbutton", "combobox", "checkbox", "alert"]) {
      expect(screen.getAllByRole(role).length).toBeGreaterThan(0);
    }
    expect(document.querySelectorAll('input[type="date"]')).toHaveLength(4);
    expect(screen.getAllByRole("button", { name: "Save changes" })).toHaveLength(2);
    expect(screen.getAllByRole("group", { name: "Steps" })).toHaveLength(2);
    expect(screen.getAllByRole("group", { name: "Jobs" })).toHaveLength(2);
  });
});
