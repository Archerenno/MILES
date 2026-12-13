import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import indexHtml from "../index.html?raw";
import App from "./App";

describe("App", () => {
  it("renders MILES", () => {
    render(<App />);
    expect(screen.getByRole("heading", { name: "MILES" })).toBeInTheDocument();
  });

  it("sets the document title to MILES", () => {
    expect(indexHtml).toContain("<title>MILES</title>");
  });
});
