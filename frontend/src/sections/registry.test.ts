import { expect, test } from "vitest";

import { sections } from "./registry";

// The backend refuses any other id, and the shell drops that failure, so the opens would be lost.
test("every section id is 1 to 40 lowercase letters, digits or hyphens", () => {
  expect(sections.length).toBeGreaterThan(0);
  expect(sections.map((s) => s.id).filter((id) => !/^[a-z0-9-]{1,40}$/.test(id))).toEqual([]);
});

test("no two sections share an id", () => {
  const ids = sections.map((s) => s.id);
  expect(ids).toEqual([...new Set(ids)]);
});

test("no two sections share a path", () => {
  // The router ignores letter case and a trailing slash.
  const paths = sections.map((s) => s.path.toLowerCase().replace(/(?<=.)\/+$/, ""));
  expect(paths).toEqual([...new Set(paths)]);
});
