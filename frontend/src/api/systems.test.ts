import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import examples from "./systems.examples.json";
import {
  archiveSystem,
  createSystem,
  getActiveSystem,
  getSystem,
  listSystems,
  setActiveSystem,
  unarchiveSystem,
  updateSystem,
  type System,
} from "./systems";

// Both directions, checked by `tsc`: a field the type lacks, or one the example lacks.
const example: System = examples.system;
const noExtraKeys: Exclude<keyof typeof examples.system, keyof System> extends never
  ? true
  : false = true;

const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  fetchMock.mockReset();
  fetchMock.mockImplementation(async () => new Response("{}"));
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("systems API", () => {
  it("has a type that matches the shared example", () => {
    expect(noExtraKeys).toBe(true);
    expect(example.name).toBe("Sample household");
  });

  it.each([
    ["list", () => listSystems(false), "GET", "/api/systems", undefined],
    ["list archived", () => listSystems(true), "GET", "/api/systems?include_archived=true", undefined],
    ["get", () => getSystem(4), "GET", "/api/systems/4", undefined],
    ["get archived", () => getSystem(4, true), "GET", "/api/systems/4?include_archived=true", undefined],
    [
      "create",
      () => createSystem({ name: "Sample shed", parent_id: 1 }),
      "POST",
      "/api/systems",
      { name: "Sample shed", parent_id: 1 },
    ],
    [
      "update",
      () => updateSystem(4, { expected_version: 2, name: "A", description: "B" }),
      "PUT",
      "/api/systems/4",
      { expected_version: 2, name: "A", description: "B" },
    ],
    ["archive", () => archiveSystem(4, 2), "POST", "/api/systems/4/archive", { expected_version: 2 }],
    [
      "unarchive",
      () => unarchiveSystem(4, 3),
      "POST",
      "/api/systems/4/unarchive",
      { expected_version: 3 },
    ],
    ["get active", () => getActiveSystem(), "GET", "/api/active-system", undefined],
    ["set active", () => setActiveSystem(4), "PUT", "/api/active-system", { system_id: 4 }],
    ["clear active", () => setActiveSystem(null), "PUT", "/api/active-system", { system_id: null }],
  ])("%s calls its route", async (_name, call, method, url, body) => {
    await call();

    const [sentUrl, init] = fetchMock.mock.calls[0]!;
    expect(sentUrl).toBe(url);
    expect(init?.method ?? "GET").toBe(method);
    expect(init?.body === undefined ? undefined : JSON.parse(init.body as string)).toEqual(body);
  });
});
