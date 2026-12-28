import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../../App";
import examples from "../../api/systems.examples.json";
import type { Primitive, RotationDefinition, System } from "../../api/systems";
import { stubFetchBesideTimer } from "../../test-timer";
import { clearDrafts } from "./drafts";

const household: System = examples.system;
/** Item A, unavailable, holds the cursor, so Item B is next. */
const held = examples.primitive as Primitive;
const advanced = examples.rotation_advance.primitive as Primitive;
const skipped = examples.rotation_skip.primitive as Primitive;

/** The example rotation with these items available, the cursor on one, at a state version. */
function rotation(
  cursor: "a" | "b",
  next: "a" | "b" | null,
  version = 1,
  available = { a: true, b: true },
): Primitive {
  const { items } = examples.rotation_definition;
  const definition: RotationDefinition = {
    kind: "rotation",
    schema_version: 1,
    items: [
      { ...items[0]!, available: available.a },
      { ...items[1]!, available: available.b },
    ],
  };
  return {
    ...held,
    definition,
    state: { cursor_item_id: `item-${cursor}` },
    derived: { next_item_id: next && `item-${next}` },
    state_version: version,
  };
}

type Handler = (body: unknown) => Response | Promise<Response>;

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const refusal = (code: string, detail = "A synthetic refusal.") =>
  json({ detail, code }, 409);

let routes: Record<string, Handler>;
/** Every systems request, as "METHOD url" and its parsed body. */
let sent: [string, unknown][];

const writes = () => sent.filter(([request]) => !request.startsWith("GET"));
const reads = (request: string) => sent.filter(([one]) => one === `GET /api${request}`).length;

const ADVANCE = "POST /api/primitives/1/rotation/advance";
const SKIP = "POST /api/primitives/1/rotation/skip";

function stubStored(...primitives: Primitive[]) {
  routes["GET /api/systems/1"] = () =>
    json({ system: household, sub_systems: [], primitives });
  routes["GET /api/primitives/1"] = () => json(primitives[0]);
}

/** A request that's answered when the test says so. */
function deferred(request: string) {
  let answer!: (response: Response) => void;
  routes[request] = () => new Promise<Response>((resolve) => (answer = resolve));
  return (response: Response) => act(async () => answer(response));
}

beforeEach(() => {
  routes = {};
  sent = [];
  stubFetchBesideTimer(async (input, init) => {
    const url = String(input);
    if (url === "/api/activity/section-opens") {
      return json({ id: 1 });
    }
    const request = `${init?.method ?? "GET"} ${url}`;
    const body: unknown = init?.body === undefined ? undefined : JSON.parse(init.body as string);
    sent.push([request, body]);
    const handler = routes[request];
    if (!handler) {
      throw new TypeError(`No stub for ${request}`);
    }
    return handler(body);
  });
});

afterEach(() => {
  clearDrafts();
  vi.unstubAllGlobals();
});

const main = () => within(screen.getByRole("main"));
const button = (name: string) => main().getByRole("button", { name });
const noButton = (name: string) =>
  expect(main().queryByRole("button", { name })).not.toBeInTheDocument();
const status = () => main().getByRole("status");
const says = (text: string) => waitFor(() => expect(status()).toHaveTextContent(text));
/** The values shown after "Cursor" or "Next", in page order. */
const values = (name: "Cursor" | "Next") =>
  main()
    .queryAllByText(name, { selector: "dt" })
    .map((term) => term.nextElementSibling!.textContent);

async function openPage(path: "/systems/1" | "/systems/1/primitives/1") {
  const user = userEvent.setup();
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
  const name = path === "/systems/1" ? household.name : held.name;
  const title = await main().findByRole("heading", { level: 1, name });
  // The page's own focus comes first, so a test's focus isn't taken back.
  await waitFor(() => expect(title).toHaveFocus());
  return user;
}

const onSystem = () => openPage("/systems/1");
const onPrimitive = () => openPage("/systems/1/primitives/1");

async function press(user: ReturnType<typeof userEvent.setup>, name: string) {
  button(name).focus();
  await user.keyboard("{Enter}");
}

describe("a rotation on the system page", () => {
  it("shows what is next, and advances with one key press", async () => {
    stubStored(rotation("a", "a"));
    routes[ADVANCE] = () =>
      json({
        primitive: rotation("b", "b", 2),
        result: { done_item_id: "item-a", cursor_moved: true, wrapped: false },
      });
    const user = await onSystem();
    expect(values("Next")).toEqual(["Item A"]);
    expect(values("Cursor")).toEqual([]);

    await press(user, "Advance");

    await says("Sample rotation: Item A is done.");
    expect(status()).not.toHaveTextContent("keeps its turn");
    expect(status()).not.toHaveTextContent("wrapped");
    expect(values("Next")).toEqual(["Item B"]);
    expect(button("Advance")).toHaveFocus();
    expect(writes()).toEqual([[ADVANCE, { expected_state_version: 1 }]]);
    expect(reads("/systems/1")).toBe(1);

    routes[ADVANCE] = () =>
      json({
        primitive: rotation("a", "a", 3),
        result: { done_item_id: "item-b", cursor_moved: true, wrapped: true },
      });
    await user.keyboard("{Enter}");

    await says("Sample rotation: Item B is done. The rotation wrapped round.");
    expect(values("Next")).toEqual(["Item A"]);
    expect(writes()[1]).toEqual([ADVANCE, { expected_state_version: 2 }]);
  });

  it("says who keeps the turn while the cursor is held", async () => {
    stubStored(held);
    routes[ADVANCE] = () => json(examples.rotation_advance);
    const user = await onSystem();
    expect(values("Next")).toEqual(["Item B"]);

    await press(user, "Advance");

    await says("Sample rotation: Item B is done. Item A keeps its turn.");
    expect(values("Next")).toEqual(["Item B"]);
  });

  it("doesn't say an only item keeps its turn from itself", async () => {
    stubStored(rotation("a", "a"));
    routes[ADVANCE] = () =>
      json({
        primitive: rotation("a", "a", 2),
        result: { done_item_id: "item-a", cursor_moved: false, wrapped: true },
      });
    const user = await onSystem();

    await press(user, "Advance");

    await says("Item A is done. The rotation wrapped round.");
    expect(status()).not.toHaveTextContent("keeps its turn");
  });

  it("skips the cursor's item", async () => {
    stubStored(held);
    routes[SKIP] = () => json(examples.rotation_skip);
    const user = await onSystem();

    await press(user, "Skip");

    await says("Sample rotation: skipped Item A.");
    expect(status()).not.toHaveTextContent("wrapped");
    expect(button("Skip")).toHaveFocus();
    expect(writes()).toEqual([[SKIP, { expected_state_version: 1 }]]);

    routes[SKIP] = () =>
      json({
        primitive: { ...held, state_version: 3 },
        result: { skipped_item_id: "item-b", wrapped: true },
      });
    await user.keyboard("{Enter}");

    await says("Sample rotation: skipped Item B. The rotation wrapped round.");
    expect(writes()[1]).toEqual([SKIP, { expected_state_version: 2 }]);
  });

  it("takes one turn for a second press before the answer", async () => {
    stubStored(held);
    const answer = deferred(ADVANCE);
    const user = await onSystem();

    await press(user, "Advance");
    await user.keyboard("{Enter}");
    expect(writes()).toHaveLength(1);

    await answer(json(examples.rotation_advance));
    await user.keyboard("{Enter}");
    expect(writes()).toHaveLength(2);
    await answer(json(examples.rotation_advance));
  });

  it.each([
    ["/systems/1", "Advance", ADVANCE, examples.rotation_advance],
    ["/systems/1", "Skip", SKIP, examples.rotation_skip],
    ["/systems/1/primitives/1", "Advance", ADVANCE, examples.rotation_advance],
  ] as const)("takes one turn for a held Enter on %s %s", async (path, name, request, body) => {
    stubStored(held);
    // Answered at once, so only the guard against a held key is left to stop the repeats.
    routes[request] = () => json(body);
    const user = await openPage(path);

    button(name).focus();
    await user.keyboard("{Enter>4/}");

    await says("Sample rotation:");
    expect(writes()).toHaveLength(1);
  });

  it("doesn't make one rotation wait for another", async () => {
    stubStored(held, { ...held, id: 2, name: "Sample second" });
    const answer = deferred(ADVANCE);
    routes["POST /api/primitives/2/rotation/advance"] = () =>
      json({
        primitive: { ...advanced, id: 2, name: "Sample second" },
        result: examples.rotation_advance.result,
      });
    const user = await onSystem();
    const advance = () => main().getAllByRole("button", { name: "Advance" });

    advance()[0]!.focus();
    await user.keyboard("{Enter}");
    advance()[1]!.focus();
    await user.keyboard("{Enter}");

    await says("Sample second: Item B is done.");
    expect(writes()).toHaveLength(2);
    await answer(json(examples.rotation_advance));
  });

  it("shows the current value after a stale refusal, without sending again", async () => {
    stubStored(rotation("a", "a"));
    routes[ADVANCE] = () => {
      stubStored(rotation("b", "b", 4));
      return refusal("stale_write");
    };
    const user = await onSystem();

    await press(user, "Advance");

    await says("This changed elsewhere, so nothing was done. This is the current value.");
    expect(values("Next")).toEqual(["Item B"]);
    expect(button("Advance")).toHaveFocus();
    expect(writes()).toHaveLength(1);

    routes[ADVANCE] = () => json(examples.rotation_advance);
    await user.keyboard("{Enter}");
    await says("is done");
    expect(writes()[1]).toEqual([ADVANCE, { expected_state_version: 4 }]);
  });

  it.each([
    ["rotation_empty", "Advance", ADVANCE, "This rotation has no items."],
    ["rotation_empty", "Skip", SKIP, "This rotation has no items."],
    ["no_available_item", "Advance", ADVANCE, "No item is available."],
  ])("shows %s from %s as a plain message", async (code, name, request, detail) => {
    stubStored(held);
    routes[request] = () => refusal(code, detail);
    const user = await onSystem();

    await press(user, name);

    await says(detail);
    expect(status()).not.toHaveTextContent("changed elsewhere");
    expect(writes()).toHaveLength(1);
    // What was shown may be out of date, so it's loaded again.
    expect(reads("/systems/1")).toBe(2);
  });

  it("says only why it can't load after a refusal, and can try again", async () => {
    stubStored(held);
    routes[ADVANCE] = () => {
      routes["GET /api/systems/1"] = () => new Response("", { status: 500 });
      return refusal("stale_write");
    };
    const user = await onSystem();

    await press(user, "Advance");

    await says("Couldn't load this (status 500).");
    expect(status()).not.toHaveTextContent("current value");
    await user.keyboard("{Enter}");
    await waitFor(() => expect(writes()).toHaveLength(2));
  });

  it.each([
    ["a failure", () => new Response("", { status: 500 }), "status 500"],
    ["no answer", undefined, "Couldn't reach MILES"],
  ])("says so on %s", async (_, handler, text) => {
    stubStored(held);
    if (handler) routes[ADVANCE] = handler;
    const user = await onSystem();

    await press(user, "Advance");

    await says(text);
    expect(reads("/systems/1")).toBe(1);
  });

  it.each([
    [[] as RotationDefinition["items"], "no items"],
    [[{ id: "item-a", label: "Item A", available: false }], "none available"],
  ])("says when nothing is next, for %j", async (items, text) => {
    stubStored({
      ...held,
      definition: { kind: "rotation", schema_version: 1, items },
      state: { cursor_item_id: items[0]?.id ?? null },
      derived: { next_item_id: null },
    });
    await onSystem();

    expect(values("Next")).toEqual([text]);
  });

  it("shows the value without actions under an archived system", async () => {
    stubStored(held);
    routes["GET /api/systems/1"] = () =>
      json({
        system: { ...household, archived_at: "2026-02-01T09:00:00Z" },
        sub_systems: [],
        primitives: [held],
      });
    await onSystem();

    expect(values("Next")).toEqual(["Item B"]);
    noButton("Advance");
    noButton("Skip");
  });
});

describe("a rotation on its own page", () => {
  it("shows the cursor and the next item, and takes both actions", async () => {
    stubStored(held);
    routes[ADVANCE] = () => json(examples.rotation_advance);
    const user = await onPrimitive();
    expect(values("Cursor")).toEqual(["Item A (unavailable)"]);
    expect(values("Next")).toEqual(["Item B"]);

    await press(user, "Advance");
    await says("Sample rotation: Item B is done. Item A keeps its turn.");
    expect(button("Advance")).toHaveFocus();

    routes[SKIP] = () =>
      json({ ...examples.rotation_skip, primitive: { ...skipped, state_version: 3 } });
    await press(user, "Skip");

    await says("Sample rotation: skipped Item A.");
    expect(values("Cursor")).toEqual(["Item B"]);
    expect(writes()).toEqual([
      [ADVANCE, { expected_state_version: 1 }],
      [SKIP, { expected_state_version: 2 }],
    ]);
  });

  it.each([
    ["an action", () => json(examples.rotation_advance), "is done"],
    ["a stale action", () => refusal("stale_write"), "changed elsewhere"],
    ["a refused action", () => refusal("no_available_item", "No item."), "No item."],
  ])("leaves an open draft alone through %s", async (_, handler, text) => {
    stubStored(held);
    routes[ADVANCE] = handler;
    const user = await onPrimitive();
    const name = () => main().getByRole("textbox", { name: "Name" });
    await user.type(name(), " mine");

    await press(user, "Advance");

    await says(text);
    expect(name()).toHaveValue("Sample rotation mine");
    expect(main().getByText("unsaved changes")).toBeInTheDocument();
    noButton("Save again");

    routes["PUT /api/primitives/1"] = () => new Response("", { status: 500 });
    await press(user, "Save");
    await waitFor(() => expect(writes()).toHaveLength(2));
    expect(writes()[1]![1]).toMatchObject({
      expected_definition_version: 1,
      name: "Sample rotation mine",
    });
  });

  it("offers the save choices when the refetch finds a newer definition", async () => {
    stubStored(held);
    routes[ADVANCE] = () => {
      stubStored({ ...held, definition_version: 2, state_version: 2 });
      return refusal("stale_write");
    };
    const user = await onPrimitive();
    await user.type(main().getByRole("textbox", { name: "Name" }), " mine");

    await press(user, "Advance");

    await says("changed elsewhere");
    expect(button("Save again")).toBeInTheDocument();
    expect(main().getByRole("textbox", { name: "Name" })).toHaveValue("Sample rotation mine");
  });

  it.each([
    ["state", { state_version: 1 }],
    ["definition", { definition_version: 1 }],
  ])("doesn't let an answer with an older %s undo a save", async (_, older) => {
    const stored = { ...held, definition_version: 2, state_version: 2 };
    stubStored({ ...stored, definition_version: 1, state_version: 1 });
    const answer = deferred(ADVANCE);
    routes["PUT /api/primitives/1"] = () => json({ ...stored, name: "Saved name" });
    const user = await onPrimitive();

    await press(user, "Advance");
    await press(user, "Save");
    await says("Saved.");
    await answer(json({ ...examples.rotation_advance, primitive: { ...stored, ...older } }));

    await says("is done");
    expect(main().getByRole("textbox", { name: "Name" })).toHaveValue("Saved name");
  });

  it("says why it can't load after a refusal", async () => {
    stubStored(held);
    routes[ADVANCE] = () => {
      routes["GET /api/primitives/1"] = () => new Response("", { status: 500 });
      return refusal("stale_write");
    };
    const user = await onPrimitive();

    await press(user, "Advance");

    await says("Couldn't load this (status 500).");
    expect(status()).not.toHaveTextContent("current value");
  });

  it("shows the values without actions when archived", async () => {
    stubStored({ ...held, archived_at: "2026-02-01T09:00:00Z" });
    await onPrimitive();

    expect(values("Next")).toEqual(["Item B"]);
    noButton("Advance");
    noButton("Skip");
  });
});
