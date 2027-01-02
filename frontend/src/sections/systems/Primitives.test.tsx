import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { BrowserRouter, MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../../App";
import examples from "../../api/systems.examples.json";
import type { Primitive, RotationDefinition, System } from "../../api/systems";
import { stubFetchBesideTimer } from "../../test-timer";
import { sections } from "../registry";
import { clearDrafts } from "./drafts";

// The header has no Systems link, so these tests put it back to leave the pages and return
// without reloading.
const linkedSections = sections.map((section) => ({ ...section, unlinked: false }));

const household: System = examples.system;
const shed: System = { ...household, id: 2, parent_id: 1, name: "Sample shed", is_active: false };
const rotation = examples.primitive as Primitive;
const definition = (...labels: string[]): RotationDefinition => ({
  kind: "rotation",
  schema_version: 1,
  items: labels.map((label) => ({ id: label.toLowerCase(), label, available: true })),
});
const three: Primitive = { ...rotation, definition: definition("One", "Two", "Three") };
const archivedAt = "2026-02-01T09:00:00Z";

type Handler = (body: unknown) => Response | Promise<Response>;

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const refusal = (status: number, code: string, errors?: unknown) => () =>
  json({ detail: "A synthetic refusal.", code, errors }, status);
const invalid = (...errors: [(string | number)[], string][]) =>
  refusal(
    422,
    "validation_failed",
    errors.map(([loc, msg]) => ({ loc, msg, type: "synthetic" })),
  );

let routes: Record<string, Handler>;
/** Every systems request, as "METHOD url" and its parsed body. */
let sent: [string, unknown][];

const writes = () => sent.filter(([request]) => !request.startsWith("GET"));

const stubSystem = (system: System = household, primitives: Primitive[] = []) => {
  routes[`GET /api/systems/${system.id}`] = () =>
    json({ system, sub_systems: [], primitives });
};
const stubPrimitive = (primitive: Primitive) => {
  routes["GET /api/primitives/1"] = () => json(primitive);
};
/** A save that stores what it's sent, at the next version. */
const stubSave = (stored: Primitive) => {
  routes["PUT /api/primitives/1"] = (body) => {
    const { expected_definition_version: version, ...values } = body as Record<string, never>;
    const saved = { ...stored, ...(values as object), definition_version: Number(version) + 1 };
    stubPrimitive(saved);
    return json(saved);
  };
};

beforeEach(() => {
  routes = {};
  sent = [];
  stubSystem();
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
  vi.restoreAllMocks();
});

function open(path: string) {
  const user = userEvent.setup();
  render(
    <MemoryRouter initialEntries={[path]}>
      <App sections={linkedSections} />
    </MemoryRouter>,
  );
  return user;
}

const PAGE = "/systems/1/primitives/1";
const NEW = "/systems/1/primitives/new/rotation";

const main = () => within(screen.getByRole("main"));
const button = (name: string) => main().getByRole("button", { name });
const noButton = (name: string) =>
  expect(main().queryByRole("button", { name })).not.toBeInTheDocument();
const field = (name: string) => main().getByRole("textbox", { name });
const labels = () => main().queryAllByRole<HTMLInputElement>("textbox", { name: "Label" });
const texts = () => labels().map((label) => label.value);
const heading = (name: string) => main().findByRole("heading", { level: 1, name });
/** The page's focus effect can run just after the heading appears. */
const focused = async (name: string) => {
  const title = await heading(name);
  await waitFor(() => expect(title).toHaveFocus());
};
const says = (text: string) =>
  waitFor(() => expect(main().getByRole("status")).toHaveTextContent(text));
const unsaved = () => main().queryByText("unsaved changes");

/** Opens the stored rotation and waits for it. */
async function openStored(primitive: Primitive = three) {
  stubPrimitive(primitive);
  const user = open(PAGE);
  await heading(primitive.name);
  return user;
}

/** Whether closing or reloading the window would ask first. */
function asksBeforeLeaving() {
  const event = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(event);
  return event.defaultPrevented;
}

describe("primitives on the system page", () => {
  it("lists each with its kind and a one-line summary", async () => {
    stubSystem(household, [rotation]);
    open("/systems/1");

    const link = await main().findByRole("link", { name: "Sample rotation" });
    expect(link).toHaveAttribute("href", PAGE);
    expect(link.parentElement).toHaveTextContent("Rotation");
    expect(link.parentElement).toHaveTextContent("2 items, 1 unavailable");
  });

  it.each([
    [[], "No items"],
    [["One"], "1 item"],
  ])("sums up a rotation of %j as %s", async (items, summary) => {
    stubSystem(household, [{ ...rotation, definition: definition(...items) }]);
    open("/systems/1");

    const link = await main().findByRole("link", { name: "Sample rotation" });
    expect(link.parentElement!.querySelector(".system-summary")!.textContent).toBe(summary);
  });

  it("adds one of the chosen kind by keyboard", async () => {
    const user = open("/systems/1");
    await heading("Sample household");
    expect(main().getByRole("combobox", { name: "Kind" })).toHaveValue("rotation");

    button("Add primitive").focus();
    await user.keyboard("{Enter}");

    await focused("New rotation");
  });

  it("shows archived ones when asked, also under an archived system", async () => {
    stubSystem({ ...household, archived_at: archivedAt });
    routes["GET /api/systems/1?include_archived=true"] = () =>
      json({
        system: household,
        sub_systems: [],
        primitives: [{ ...rotation, archived_at: archivedAt }],
      });
    const user = open("/systems/1");
    await heading("Sample household");
    noButton("Add primitive");

    await user.click(main().getByRole("checkbox", { name: "Show archived primitives" }));

    const link = await main().findByRole("link", { name: "Sample rotation" });
    expect(link.parentElement).toHaveTextContent("archived");
  });
});

describe("saving", () => {
  it("makes a new rotation by keyboard, with ids that are never shown", async () => {
    let created!: Primitive;
    routes["POST /api/systems/1/primitives"] = (body) => {
      created = { ...rotation, ...(body as object) };
      stubPrimitive(created);
      return json(created, 201);
    };
    const user = open(NEW);
    await heading("New rotation");

    await user.type(field("Name"), "Sample chores");
    await user.type(field("Notes"), "Invented.");
    button("Add item").focus();
    await user.keyboard("{Enter}");
    expect(labels()[0]).toHaveFocus();
    await user.keyboard("Sweep");
    button("Add item").focus();
    await user.keyboard("{Enter}Water");
    await user.click(main().getAllByRole("checkbox", { name: "Available" })[1]!);
    await user.type(labels()[1]!, "{Enter}");

    await says("Saved.");
    const body = writes()[0]![1] as { definition: RotationDefinition };
    const ids = body.definition.items.map((item) => item.id);
    expect(body).toEqual({
      name: "Sample chores",
      notes: "Invented.",
      definition: {
        kind: "rotation",
        schema_version: 1,
        items: [
          { id: ids[0], label: "Sweep", available: true },
          { id: ids[1], label: "Water", available: false },
        ],
      },
    });
    expect(new Set(ids).size).toBe(2);
    for (const id of ids) {
      expect(id).toMatch(/^[a-z0-9][a-z0-9_-]{0,39}$/);
      expect(screen.getByRole("main").textContent).not.toContain(id);
      expect(screen.queryByDisplayValue(id)).not.toBeInTheDocument();
    }
    await focused("Sample chores");
    expect(unsaved()).not.toBeInTheDocument();
    expect(asksBeforeLeaving()).toBe(false);
  });

  it("says a new one is saved once, not again after a reload or Back", async () => {
    let created!: Primitive;
    routes["POST /api/systems/1/primitives"] = (body) => {
      created = { ...rotation, ...(body as object) };
      stubPrimitive(created);
      return json(created, 201);
    };
    // The browser's own history, which keeps an entry's state as the app's router does.
    window.history.pushState(null, "", NEW);
    const app = (
      <BrowserRouter>
        <App />
      </BrowserRouter>
    );
    const user = userEvent.setup();
    const first = render(app);
    await heading("New rotation");
    await user.type(field("Name"), "Sample chores{Enter}");
    await says("Saved.");
    await heading("Sample chores");

    first.unmount();
    render(app);
    await heading("Sample chores");
    expect(main().getByRole("status")).toBeEmptyDOMElement();

    await user.click(main().getByRole("link", { name: "Sample household" }));
    await heading("Sample household");
    act(() => window.history.back());
    await heading("Sample chores");
    expect(main().getByRole("status")).toBeEmptyDOMElement();
    window.history.pushState(null, "", "/");
  });

  it("sends the whole definition at the loaded version, then at the new one", async () => {
    stubSave(three);
    const user = await openStored();

    await user.type(field("Name"), " two{Enter}");

    await says("Saved.");
    expect(writes()[0]).toEqual([
      "PUT /api/primitives/1",
      {
        expected_definition_version: 1,
        name: "Sample rotation two",
        notes: three.notes,
        definition: three.definition,
      },
    ]);
    expect(unsaved()).not.toBeInTheDocument();
    await user.click(button("Save"));
    await waitFor(() => expect(writes()).toHaveLength(2));
    expect(writes()[1]![1]).toMatchObject({ expected_definition_version: 2 });
  });

  it("sends once for a second press, and keeps what is typed meanwhile", async () => {
    let answer!: (response: Response) => void;
    routes["PUT /api/primitives/1"] = () => new Promise<Response>((resolve) => (answer = resolve));
    const user = await openStored();

    await user.type(field("Name"), "X{Enter}{Enter}");
    await user.type(field("Name"), "{Backspace}");
    await act(async () =>
      answer(json({ ...three, name: "Sample rotationX", definition_version: 2 })),
    );

    expect(writes()).toHaveLength(1);
    expect(field("Name")).toHaveValue("Sample rotation");
    expect(unsaved()).toBeInTheDocument();
    expect(main().queryByRole("button", { name: "Save again" })).not.toBeInTheDocument();
  });

  it("waits for a save that is on its way when the page is opened again", async () => {
    let answer!: (response: Response) => void;
    routes["PUT /api/primitives/1"] = () => new Promise<Response>((resolve) => (answer = resolve));
    const user = await openStored();
    await user.type(field("Name"), "X{Enter}");

    stubSystem(household, [three]);
    await user.click(main().getByRole("link", { name: "Sample household" }));
    await user.click(await main().findByRole("link", { name: "Sample rotation" }));
    expect(main().getByText("Loading…")).toBeInTheDocument();

    const saved = { ...three, name: "Sample rotationX", definition_version: 2 };
    stubPrimitive(saved);
    await act(async () => answer(json(saved)));

    expect(await heading("Sample rotationX")).toBeInTheDocument();
    expect(unsaved()).not.toBeInTheDocument();
  });

  it.each([
    ["a failure", () => new Response("", { status: 500 }), "status 500"],
    ["no answer", undefined, "Couldn't reach MILES"],
  ])("says so on %s and keeps the edits", async (_, handler, text) => {
    if (handler) routes["PUT /api/primitives/1"] = handler;
    const user = await openStored();

    await user.type(field("Name"), "X{Enter}");

    await says(text);
    expect(field("Name")).toHaveValue("Sample rotationX");
    expect(unsaved()).toBeInTheDocument();
  });
});

describe("errors from a 422", () => {
  it("puts each message beside its field and focuses the first on the page", async () => {
    routes["PUT /api/primitives/1"] = invalid(
      [["definition", "items", 1, "label"], "Label sentence."],
      [["notes"], "Notes sentence."],
    );
    const user = await openStored();

    await user.click(button("Save"));

    await waitFor(() => expect(field("Notes")).toHaveAccessibleDescription("Notes sentence."));
    expect(labels()[1]).toHaveAccessibleDescription("Label sentence.");
    expect(labels()[1]).toHaveAttribute("aria-invalid", "true");
    expect(labels()[0]).not.toHaveAttribute("aria-invalid");
    expect(field("Notes")).toHaveFocus();
    expect(main().getByRole("alert")).toBeEmptyDOMElement();
  });

  it.each([
    [["name"], () => field("Name")],
    [["definition", "items", 2, "label"], () => labels()[2]!],
    [
      ["definition", "items", 0, "available"],
      () => main().getAllByRole("checkbox", { name: "Available" })[0]!,
    ],
  ])("focuses the field at %j", async (loc, control) => {
    routes["PUT /api/primitives/1"] = invalid([loc, "Synthetic sentence."]);
    const user = await openStored();

    await user.click(button("Save"));

    await waitFor(() => expect(control()).toHaveFocus());
    expect(control()).toHaveAccessibleDescription("Synthetic sentence.");
  });

  it("lists messages that match no field at the top", async () => {
    routes["PUT /api/primitives/1"] = invalid(
      [["definition", "items"], "Too many."],
      [["definition", "items", 1, "id"], "This id is used twice."],
      [[], "Bad body."],
    );
    const user = await openStored();

    await user.click(button("Save"));

    const alert = main().getByRole("alert");
    await waitFor(() => expect(within(alert).getAllByRole("listitem")).toHaveLength(3));
    expect(alert).toHaveTextContent("Too many.This id is used twice.Bad body.");
  });

  it("keeps a message with its row when the row moves, and clears it on the next save", async () => {
    routes["PUT /api/primitives/1"] = invalid([["definition", "items", 1, "label"], "Wrong."]);
    const user = await openStored();
    await user.click(button("Save"));
    await waitFor(() => expect(labels()[1]).toHaveFocus());

    await user.keyboard("{Alt>}{ArrowUp}{/Alt}");

    expect(labels()[0]).toHaveValue("Two");
    expect(labels()[0]).toHaveAccessibleDescription("Wrong.");
    expect(labels()[1]).not.toHaveAttribute("aria-invalid");

    stubSave(three);
    await user.click(button("Save"));
    await says("Saved.");
    expect(labels()[0]).not.toHaveAttribute("aria-invalid");
  });
});

describe("reordering by keyboard", () => {
  it("moves a row with focus following, and saves the new order", async () => {
    stubSave(three);
    const user = await openStored();
    labels()[2]!.focus();

    await user.keyboard("{Alt>}{ArrowUp}{ArrowUp}{/Alt}");

    expect(texts()).toEqual(["Three", "One", "Two"]);
    expect(labels()[0]).toHaveFocus();

    button("Move item 1 down").focus();
    await user.keyboard("{Enter}");
    expect(texts()).toEqual(["One", "Three", "Two"]);
    expect(button("Move item 2 down")).toHaveFocus();

    await user.click(button("Save"));
    await says("Saved.");
    const body = writes()[0]![1] as { definition: RotationDefinition };
    expect(body.definition.items.map((item) => item.id)).toEqual(["one", "three", "two"]);
  });

  it("moves focus to the next row after a removal", async () => {
    const user = await openStored();
    button("Remove item 2").focus();

    await user.keyboard("{Enter}");

    expect(texts()).toEqual(["One", "Three"]);
    expect(labels()[1]).toHaveFocus();
  });
});

describe("drafts", () => {
  it("restores the edits after leaving and returning, and asks before closing", async () => {
    stubSystem(household, [three]);
    const user = await openStored();
    expect(unsaved()).not.toBeInTheDocument();
    expect(asksBeforeLeaving()).toBe(false);

    await user.type(labels()[0]!, " more");
    expect(unsaved()).toBeInTheDocument();
    expect(asksBeforeLeaving()).toBe(true);

    await user.click(screen.getByRole("link", { name: "Home" }));
    expect(asksBeforeLeaving()).toBe(true);
    routes["GET /api/systems"] = () => json({ systems: [household] });
    await user.click(screen.getByRole("link", { name: "Systems" }));
    await user.click(await main().findByRole("link", { name: "Sample household" }));
    await user.click(await main().findByRole("link", { name: "Sample rotation" }));

    await waitFor(() => expect(texts()).toEqual(["One more", "Two", "Three"]));
    expect(unsaved()).toBeInTheDocument();
    expect(writes()).toEqual([]);
  });

  it("drops edits that are undone", async () => {
    const user = await openStored();

    await user.type(field("Name"), "X{Backspace}");

    expect(unsaved()).not.toBeInTheDocument();
    expect(asksBeforeLeaving()).toBe(false);
  });

  it("keeps a new one's draft for its own system and kind, never in storage", async () => {
    stubSystem(shed);
    const set = vi.spyOn(Storage.prototype, "setItem");
    const user = open(NEW);
    await heading("New rotation");
    await user.type(field("Name"), "Sample draft");
    await user.click(main().getByRole("link", { name: "Sample household" }));
    await heading("Sample household");

    button("Add primitive").focus();
    await user.keyboard("{Enter}");
    await heading("New rotation");

    await waitFor(() => expect(field("Name")).toHaveValue("Sample draft"));
    expect(set).not.toHaveBeenCalled();
  });

  it("gives another system its own new draft", async () => {
    stubSystem(shed);
    const user = open(NEW);
    await heading("New rotation");
    await user.type(field("Name"), "Sample draft");
    await user.click(main().getByRole("link", { name: "All systems" }));

    routes["GET /api/systems"] = () => json({ systems: [household, shed] });
    stubSystem();
    await user.click(screen.getByRole("link", { name: "Home" }));
    await user.click(screen.getByRole("link", { name: "Systems" }));
    await user.click(await main().findByRole("link", { name: "Sample shed" }));
    await heading("Sample shed");
    button("Add primitive").focus();
    await user.keyboard("{Enter}");
    await heading("New rotation");

    await waitFor(() => expect(field("Name")).toHaveValue(""));
  });
});

describe("a stale save", () => {
  const elsewhere: Primitive = { ...three, name: "Renamed elsewhere", definition_version: 5 };

  async function refusedSave() {
    routes["PUT /api/primitives/1"] = () => {
      stubPrimitive(elsewhere);
      return refusal(409, "stale_write")();
    };
    const user = await openStored();
    await user.type(field("Name"), " mine{Enter}");
    await says("This changed elsewhere, so nothing was saved.");
    return user;
  }

  it("keeps the draft, explains and offers the two choices", async () => {
    await refusedSave();

    expect(field("Name")).toHaveValue("Sample rotation mine");
    expect(main().getByText(/your edits are kept/)).toBeInTheDocument();
    expect(main().getByText(/your edits are kept/).parentElement).toHaveFocus();
    expect(button("Save again")).toBeInTheDocument();
    expect(button("Load latest")).toBeInTheDocument();
    noButton("Save");
    expect(writes()).toHaveLength(1);
  });

  it("saves the draft over the newer version on save again", async () => {
    const user = await refusedSave();
    // It moves once more before the choice is made.
    stubPrimitive({ ...elsewhere, definition_version: 7 });
    stubSave(three);

    await user.click(button("Save again"));

    await says("Saved.");
    expect(writes()[1]![1]).toMatchObject({
      expected_definition_version: 7,
      name: "Sample rotation mine",
    });
    expect(field("Name")).toHaveValue("Sample rotation mine");
    expect(field("Name")).toHaveFocus();
    expect(unsaved()).not.toBeInTheDocument();
    noButton("Save again");
  });

  it("drops the draft on load latest", async () => {
    const user = await refusedSave();

    await user.click(button("Load latest"));

    await says("Loaded the latest version.");
    expect(field("Name")).toHaveValue("Renamed elsewhere");
    expect(field("Name")).toHaveFocus();
    expect(unsaved()).not.toBeInTheDocument();
    expect(writes()).toHaveLength(1);
    expect(button("Save")).toBeInTheDocument();
  });

  it("isn't settled by Enter, which still sends the version the edits began from", async () => {
    // With no items the name is the only text input, so Enter submits without a save button.
    const bare: Primitive = { ...three, definition: definition() };
    routes["PUT /api/primitives/1"] = () => {
      stubPrimitive({ ...bare, definition_version: 5 });
      return refusal(409, "stale_write")();
    };
    const user = await openStored(bare);
    await user.type(field("Name"), " mine{Enter}");
    await says("nothing was saved");

    await user.type(field("Name"), "{Enter}");

    await waitFor(() => expect(writes()).toHaveLength(2));
    expect(writes()[1]![1]).toMatchObject({ expected_definition_version: 1 });
  });

  it("is noticed when a draft is restored over a newer version", async () => {
    stubSystem(household, [three]);
    const user = await openStored();
    await user.type(field("Name"), " mine");
    await user.click(main().getByRole("link", { name: "Sample household" }));
    stubPrimitive(elsewhere);

    await user.click(await main().findByRole("link", { name: "Sample rotation" }));

    await waitFor(() => expect(button("Save again")).toBeInTheDocument());
    expect(field("Name")).toHaveValue("Sample rotation mine");
    noButton("Save");
  });
});

describe("archive", () => {
  const archived: Primitive = { ...three, archived_at: archivedAt, definition_version: 2 };

  it("asks, then archives and unarchives, keeping unsaved edits", async () => {
    routes["POST /api/primitives/1/archive"] = () => json(archived);
    routes["POST /api/primitives/1/unarchive"] = () =>
      json({ ...three, definition_version: 3 });
    const user = await openStored();
    await user.type(field("Name"), " mine");

    await user.click(button("Archive"));
    expect(button("Cancel")).toHaveFocus();
    await user.click(button("Confirm archive"));

    await says("Archived.");
    expect(button("Unarchive")).toHaveFocus();
    expect(field("Name")).toHaveValue("Sample rotation mine");
    expect(field("Name")).toHaveAttribute("readonly");
    expect(labels()[0]).toBeDisabled();
    expect(button("Add item")).toBeDisabled();
    noButton("Save");
    noButton("Save again");

    await user.click(button("Unarchive"));

    await says("Unarchived.");
    expect(button("Archive")).toHaveFocus();
    expect(button("Save")).toBeInTheDocument();
    noButton("Save again");
    expect(writes()).toEqual([
      ["POST /api/primitives/1/archive", { expected_definition_version: 1 }],
      ["POST /api/primitives/1/unarchive", { expected_definition_version: 2 }],
    ]);
  });

  it("loads again when the archive is refused as stale", async () => {
    routes["POST /api/primitives/1/archive"] = () => {
      stubPrimitive({ ...three, name: "Renamed elsewhere", definition_version: 2 });
      return refusal(409, "stale_write")();
    };
    const user = await openStored();

    await user.click(button("Archive"));
    await user.click(button("Confirm archive"));

    await says("nothing was saved");
    expect(await heading("Renamed elsewhere")).toBeInTheDocument();
  });

  it("is read-only when the system above is archived", async () => {
    stubSystem({ ...household, archived_at: archivedAt });
    await openStored();

    expect(main().getByText(/Its system is archived/)).toBeInTheDocument();
    expect(labels()[0]).toBeDisabled();
    noButton("Save");
    noButton("Archive");
  });
});

describe("addresses with nothing at them", () => {
  it.each([
    "/systems/1/primitives/abc",
    "/systems/1/primitives/new/waterfall",
    "/systems/1/primitives/new/toString",
    "/systems/abc/primitives/1",
    "/systems/1/primitives/99",
  ])("says so for %s", async (path) => {
    routes["GET /api/primitives/99"] = refusal(404, "not_found");
    open(path);

    await focused("Primitive not found");
    expect(writes()).toEqual([]);
  });

  it("doesn't show a primitive under another system's address", async () => {
    stubPrimitive({ ...rotation, system_id: 2 });
    open(PAGE);

    expect(await heading("Primitive not found")).toBeInTheDocument();
  });
});
