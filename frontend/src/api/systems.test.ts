import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import examples from "./systems.examples.json";
import {
  advanceRotation,
  archivePrimitive,
  archiveSystem,
  createPrimitive,
  createSystem,
  getActiveSystem,
  getPrimitive,
  getSystem,
  listSystems,
  setActiveSystem,
  skipRotation,
  unarchivePrimitive,
  unarchiveSystem,
  updatePrimitive,
  updateSystem,
  type AdvanceAnswer,
  type Primitive,
  type RotationDefinition,
  type RotationDerived,
  type RotationState,
  type SkipAnswer,
  type System,
} from "./systems";

// Checked by `tsc`. A JSON import widens literals such as "rotation" to `string`, so the values
// of those are checked at run time below.
type Widen<T> = T extends string
  ? string
  : T extends number
    ? number
    : T extends boolean
      ? boolean
      : T extends object
        ? { [K in keyof T]: Widen<T[K]> }
        : T;

/** The keys an example has and its type lacks, at any depth. */
type ExtraKeys<E, T> = E extends readonly (infer Item)[]
  ? T extends readonly (infer Typed)[]
    ? ExtraKeys<Item, Typed>
    : never
  : E extends object
    ?
        | Exclude<keyof E, keyof T>
        | { [K in keyof E & keyof T]: ExtraKeys<E[K], NonNullable<T[K]>> }[keyof E & keyof T]
    : never;

type NoExtraKeys<E, T> = [ExtraKeys<E, T>] extends [never] ? true : false;

// A field the type has and the example lacks, or one of another type, fails here.
const system: System = examples.system;
const primitive: Widen<Primitive> = examples.primitive;
const definition: Widen<RotationDefinition> = examples.rotation_definition;
const rotationState: Widen<RotationState> = examples.rotation_state;
const rotationDerived: Widen<RotationDerived> = examples.primitive.derived;
const advanceAnswer: Widen<AdvanceAnswer> = examples.rotation_advance;
const skipAnswer: Widen<SkipAnswer> = examples.rotation_skip;

// And a field the example has and the type lacks fails here.
const noExtraKeys: [
  NoExtraKeys<typeof examples.system, System>,
  NoExtraKeys<typeof examples.primitive, Primitive & { definition: RotationDefinition }>,
  NoExtraKeys<typeof examples.rotation_definition, RotationDefinition>,
  NoExtraKeys<typeof examples.rotation_state, RotationState>,
  NoExtraKeys<typeof examples.primitive.derived, RotationDerived>,
  NoExtraKeys<
    typeof examples.rotation_advance,
    AdvanceAnswer & { primitive: { definition: RotationDefinition } }
  >,
  NoExtraKeys<
    typeof examples.rotation_skip,
    SkipAnswer & { primitive: { definition: RotationDefinition } }
  >,
] = [true, true, true, true, true, true, true];

const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  fetchMock.mockReset();
  fetchMock.mockImplementation(async () => new Response("{}"));
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

const emptyRotation: RotationDefinition = { kind: "rotation", schema_version: 1, items: [] };

describe("systems API", () => {
  it("has types that match the shared examples", () => {
    expect(noExtraKeys).not.toContain(false);
    expect(system.name).toBe("Sample household");
    expect(primitive.definition).toEqual(definition);
    expect(rotationState.cursor_item_id).toBe("item-a");
    expect(rotationDerived.next_item_id).toBe("item-b");
    expect(advanceAnswer.result.done_item_id).toBe("item-b");
    expect(skipAnswer.result.skipped_item_id).toBe("item-a");
    expect([primitive.kind, definition.kind, definition.schema_version]).toEqual([
      "rotation",
      "rotation",
      1,
    ]);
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
    [
      "create primitive",
      () => createPrimitive(4, { name: "A", notes: "", definition: emptyRotation }),
      "POST",
      "/api/systems/4/primitives",
      { name: "A", notes: "", definition: emptyRotation },
    ],
    [
      "advance",
      () => advanceRotation(7, 2),
      "POST",
      "/api/primitives/7/rotation/advance",
      { expected_state_version: 2 },
    ],
    [
      "skip",
      () => skipRotation(7, 3),
      "POST",
      "/api/primitives/7/rotation/skip",
      { expected_state_version: 3 },
    ],
    ["get primitive", () => getPrimitive(7), "GET", "/api/primitives/7", undefined],
    [
      "update primitive",
      () =>
        updatePrimitive(7, {
          expected_definition_version: 2,
          name: "A",
          notes: "B",
          definition: emptyRotation,
        }),
      "PUT",
      "/api/primitives/7",
      { expected_definition_version: 2, name: "A", notes: "B", definition: emptyRotation },
    ],
    [
      "archive primitive",
      () => archivePrimitive(7, 2),
      "POST",
      "/api/primitives/7/archive",
      { expected_definition_version: 2 },
    ],
    [
      "unarchive primitive",
      () => unarchivePrimitive(7, 3),
      "POST",
      "/api/primitives/7/unarchive",
      { expected_definition_version: 3 },
    ],
  ])("%s calls its route", async (_name, call, method, url, body) => {
    await call();

    const [sentUrl, init] = fetchMock.mock.calls[0]!;
    expect(sentUrl).toBe(url);
    expect(init?.method ?? "GET").toBe(method);
    expect(init?.body === undefined ? undefined : JSON.parse(init.body as string)).toEqual(body);
  });
});
