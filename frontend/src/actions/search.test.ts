import { describe, expect, it } from "vitest";

import { search } from "./search";

const entries = [
  { label: "Go to Home" },
  { label: "Go to Calendar" },
  { label: "Show keyboard shortcuts", keywords: ["help"] },
];
const labels = (query: string) => search(entries, query).map(({ label }) => label);

describe("search", () => {
  it("keeps everything, in order, for an empty query", () => {
    expect(labels("  ")).toEqual(entries.map(({ label }) => label));
  });

  it("matches the starts of words, in any case and order", () => {
    expect(labels("CAL go")).toEqual(["Go to Calendar"]);
    expect(labels("ho")).toEqual(["Go to Home"]);
  });

  it("needs every typed word", () => {
    expect(labels("go keyboard")).toEqual([]);
  });

  it("matches keywords", () => {
    expect(labels("hel")).toEqual(["Show keyboard shortcuts"]);
  });
});
