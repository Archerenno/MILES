import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { FormError } from "./FormError";

describe("FormError", () => {
  it("keeps one alert region mounted while its messages change", () => {
    const { rerender } = render(<FormError messages={[]} />);
    const region = screen.getByRole("alert");
    expect(region).toBeEmptyDOMElement();

    rerender(<FormError messages={["Sample error"]} />);
    expect(screen.getByRole("alert")).toBe(region);
    expect(region).toHaveTextContent("Sample error");
    expect(within(region).queryByRole("list")).not.toBeInTheDocument();

    rerender(<FormError messages={["First", "Second", "Third"]} />);
    expect(screen.getByRole("alert")).toBe(region);
    const lines = within(region).getAllByRole("listitem");
    expect(lines.map((line) => line.textContent)).toEqual(["First", "Second", "Third"]);

    rerender(<FormError messages={[]} />);
    expect(screen.getByRole("alert")).toBe(region);
    expect(region).toBeEmptyDOMElement();
  });
});
