import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../../App";
import examples from "../../api/systems.examples.json";
import type { System } from "../../api/systems";
import { stubFetchBesideTimer } from "../../test-timer";
import { sections } from "../registry";

// The header has no Systems link, so these tests put it back to leave the pages and return
// without reloading.
const linkedSections = sections.map((section) => ({ ...section, unlinked: false }));

const HELP =
  "The active time system is the one you're working under now. It's separate from the system document MILES answers from.";

const household: System = examples.system;
const make = (over: Partial<System>): System => ({ ...household, is_active: false, ...over });
const shed = make({ id: 2, parent_id: 1, name: "Sample shed", description: "" });
const garden = make({ id: 3, name: "Sample garden", description: "" });
const archivedAt = "2026-02-01T09:00:00Z";

type Handler = (body: unknown) => Response | Promise<Response>;

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const refusal = (status: number, code: string, detail: string, errors?: unknown) => () =>
  json({ detail, code, errors }, status);
const invalid = (...errors: [string, string][]) =>
  refusal(
    422,
    "validation_failed",
    "The request isn't valid.",
    errors.map(([field, msg]) => ({ loc: [field], msg, type: "synthetic" })),
  );
const detail = (system: System, subSystems: System[] = []) => () =>
  json({ system, sub_systems: subSystems, primitives: [] });
const list = (...systems: System[]) => () => json({ systems });

let routes: Record<string, Handler>;
/** Every systems request, as "METHOD url" and its parsed body. */
let sent: [string, unknown][];

const writes = () => sent.filter(([request]) => !request.startsWith("GET"));
const requests = (request: string) => sent.filter(([made]) => made === request).length;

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

const main = () => within(screen.getByRole("main"));
const button = (name: string) => main().getByRole("button", { name });
const noButton = (name: string) =>
  expect(main().queryByRole("button", { name })).not.toBeInTheDocument();
const field = (name: string) => main().getByRole("textbox", { name });
const heading = (name: string) => main().findByRole("heading", { level: 1, name });
const status = () => main().getByRole("status");
const says = (text: string) => waitFor(() => expect(status()).toHaveTextContent(text));
const linkTo = (name: string) => main().getByRole("link", { name });

describe("Systems list page", () => {
  const listed = () => list(household, shed, garden);

  it("shows sub-systems indented under their system and marks the active one", async () => {
    routes["GET /api/systems"] = listed();
    open("/systems");

    await main().findByRole("link", { name: "Sample shed" });
    const item = linkTo("Sample household").closest("li")!;
    expect(within(item).getByRole("link", { name: "Sample shed" })).toHaveAttribute(
      "href",
      "/systems/2",
    );
    expect(within(item).queryByRole("link", { name: "Sample garden" })).not.toBeInTheDocument();
    expect(linkTo("Sample household").parentElement).toHaveTextContent("active time system");
    expect(linkTo("Sample garden").parentElement).not.toHaveTextContent("active time system");
    expect(main().getByText(HELP)).toBeInTheDocument();
  });

  it("moves focus to the heading, then Tab reaches the new system's name", async () => {
    routes["GET /api/systems"] = list();
    const user = open("/systems");

    expect(await heading("Systems")).toHaveFocus();
    await user.tab();
    expect(field("New system name")).toHaveFocus();
  });

  it("moves focus to the heading when opened from the navigation", async () => {
    routes["GET /api/systems"] = list();
    const user = open("/");

    await user.click(screen.getByRole("link", { name: "Systems" }));

    expect(await heading("Systems")).toHaveFocus();
  });

  it("creates a system with a name and Enter", async () => {
    routes["GET /api/systems"] = list();
    routes["POST /api/systems"] = () => {
      routes["GET /api/systems"] = list(garden);
      return json(garden, 201);
    };
    const user = open("/systems");
    await main().findByText("No systems to show.");

    await user.type(field("New system name"), "Sample garden{Enter}");

    await says("Created Sample garden.");
    expect(await main().findByRole("link", { name: "Sample garden" })).toBeInTheDocument();
    expect(writes()).toEqual([["POST /api/systems", { name: "Sample garden" }]]);
    expect(field("New system name")).toHaveValue("");
    expect(field("New system name")).toHaveFocus();
  });

  it("sends once for a second Enter while the first is on its way", async () => {
    routes["GET /api/systems"] = list();
    routes["POST /api/systems"] = () => new Promise<Response>(() => {});
    const user = open("/systems");

    await user.type(field("New system name"), "Sample garden{Enter}{Enter}");

    expect(writes()).toHaveLength(1);
  });

  it("shows a 422 beside the name, keeps the text and focuses the field", async () => {
    routes["GET /api/systems"] = list();
    routes["POST /api/systems"] = invalid(["name", "Enter a name."]);
    const user = open("/systems");

    await user.type(field("New system name"), "   ");
    await user.click(button("Add system"));

    await waitFor(() => expect(field("New system name")).toHaveAccessibleDescription("Enter a name."));
    expect(field("New system name")).toHaveAttribute("aria-invalid", "true");
    expect(field("New system name")).toHaveFocus();
    expect(field("New system name")).toHaveValue("   ");
    expect(status()).toBeEmptyDOMElement();
  });

  it("lists a 422 that matches no field above the form", async () => {
    routes["GET /api/systems"] = list();
    routes["POST /api/systems"] = invalid(["parent_id", "Synthetic sentence."]);
    const user = open("/systems");

    await user.type(field("New system name"), "x{Enter}");

    await waitFor(() => expect(main().getByRole("alert")).toHaveTextContent("Synthetic sentence."));
    expect(field("New system name")).not.toHaveAttribute("aria-invalid");
  });

  it("shows and hides archived systems, their sub-systems marked too", async () => {
    routes["GET /api/systems"] = list(household);
    routes["GET /api/systems?include_archived=true"] = list(
      household,
      { ...garden, archived_at: archivedAt },
      make({ id: 4, parent_id: 3, name: "Sample pond" }),
    );
    const user = open("/systems");
    await main().findByRole("link", { name: "Sample household" });

    await user.click(main().getByRole("checkbox", { name: "Show archived" }));

    await main().findByRole("link", { name: "Sample garden" });
    expect(linkTo("Sample garden").parentElement).toHaveTextContent("archived");
    expect(linkTo("Sample pond").parentElement).toHaveTextContent("archived");
    expect(linkTo("Sample household").parentElement).not.toHaveTextContent("archived");

    await user.click(main().getByRole("checkbox", { name: "Show archived" }));

    await waitFor(() =>
      expect(main().queryByRole("link", { name: "Sample garden" })).not.toBeInTheDocument(),
    );
  });

  it("says when the list can't be loaded", async () => {
    routes["GET /api/systems"] = () => new Response("Internal Server Error", { status: 500 });
    open("/systems");

    await says("Couldn't load this (status 500).");
    expect(main().queryByText("Loading…")).not.toBeInTheDocument();
  });

  it("clears a load error once a later load succeeds", async () => {
    routes["GET /api/systems"] = () => new Response("", { status: 500 });
    routes["GET /api/systems?include_archived=true"] = list(garden);
    const user = open("/systems");
    await says("Couldn't load this (status 500).");

    await user.click(main().getByRole("checkbox", { name: "Show archived" }));

    await main().findByRole("link", { name: "Sample garden" });
    expect(status()).toBeEmptyDOMElement();
  });

  it("keeps what was created when the list loads again", async () => {
    routes["GET /api/systems"] = () => new Response("", { status: 500 });
    routes["POST /api/systems"] = () => {
      routes["GET /api/systems"] = list(garden);
      return json(garden, 201);
    };
    const user = open("/systems");
    await says("Couldn't load this (status 500).");

    await user.type(field("New system name"), "Sample garden{Enter}");

    await main().findByRole("link", { name: "Sample garden" });
    expect(status()).toHaveTextContent("Created Sample garden.");
  });

  it("says when MILES can't be reached", async () => {
    open("/systems");

    await says("Couldn't reach MILES.");
  });
});

describe("System page", () => {
  const stubHousehold = (system: System = household, subSystems: System[] = [shed]) => {
    routes["GET /api/systems/1"] = detail(system, subSystems);
  };

  it("opens with focus on the heading and the form filled in", async () => {
    stubHousehold();
    open("/systems/1");

    const title = await heading("Sample household");
    expect(title).toHaveFocus();
    expect(field("Name")).toHaveValue("Sample household");
    expect(field("Description")).toHaveValue("An invented system for tests.");
    expect(linkTo("Sample shed")).toHaveAttribute("href", "/systems/2");
    expect(linkTo("All systems")).toHaveAttribute("href", "/systems");
  });

  it("moves focus to the heading of the sub-system it goes to", async () => {
    stubHousehold();
    routes["GET /api/systems/2"] = detail(shed);
    const user = open("/systems/1");
    await heading("Sample household");

    await user.click(linkTo("Sample shed"));

    expect(await heading("Sample shed")).toHaveFocus();
    expect(field("Name")).toHaveValue("Sample shed");
  });

  it("saves the name and description at the loaded version", async () => {
    stubHousehold();
    routes["PUT /api/systems/1"] = () =>
      json({ ...household, name: "Sample home", description: "New text.", version: 2 });
    const user = open("/systems/1");
    await heading("Sample household");

    await user.clear(field("Description"));
    await user.type(field("Description"), "New text.");
    await user.clear(field("Name"));
    await user.type(field("Name"), " Sample home {Enter}");

    await says("Saved.");
    expect(writes()).toEqual([
      [
        "PUT /api/systems/1",
        { expected_version: 1, name: " Sample home ", description: "New text." },
      ],
    ]);
    // The server trims the name.
    expect(field("Name")).toHaveValue("Sample home");
    expect(await heading("Sample home")).toBeInTheDocument();

    await user.click(button("Save"));
    await waitFor(() => expect(writes()).toHaveLength(2));
    expect(writes()[1]![1]).toMatchObject({ expected_version: 2 });
  });

  it("keeps what is typed while a save is on its way", async () => {
    stubHousehold();
    let answer!: (response: Response) => void;
    routes["PUT /api/systems/1"] = () => new Promise<Response>((resolve) => (answer = resolve));
    const user = open("/systems/1");
    await heading("Sample household");

    await user.type(field("Name"), " one{Enter}");
    await user.type(field("Name"), " two");
    await act(async () =>
      answer(json({ ...household, name: "Sample household one", version: 2 })),
    );

    await says("Saved.");
    expect(field("Name")).toHaveValue("Sample household one two");
  });

  it("keeps text changed back while a save is on its way", async () => {
    stubHousehold();
    let answer!: (response: Response) => void;
    routes["PUT /api/systems/1"] = () => new Promise<Response>((resolve) => (answer = resolve));
    const user = open("/systems/1");
    await heading("Sample household");

    await user.type(field("Name"), "X{Enter}");
    await user.type(field("Name"), "{Backspace}");
    await act(async () => answer(json({ ...household, name: "Sample householdX", version: 2 })));

    await says("Saved.");
    expect(field("Name")).toHaveValue("Sample household");
  });

  it("follows the server again for text changed back during a refused save", async () => {
    stubHousehold();
    let answer!: (response: Response) => void;
    routes["PUT /api/systems/1"] = () => new Promise<Response>((resolve) => (answer = resolve));
    const user = open("/systems/1");
    await heading("Sample household");

    await user.type(field("Name"), "X{Enter}");
    await user.type(field("Name"), "{Backspace}");
    stubHousehold({ ...household, name: "Renamed elsewhere", version: 2 });
    await act(async () => answer(refusal(409, "stale_write", "Synthetic.")()));

    await says("it wasn't saved");
    expect(field("Name")).toHaveValue("Renamed elsewhere");
  });

  it.each([
    ["the system", 1, "stale_write"],
    ["its parent", 2, "archived"],
  ])("says a save was not made when %s was archived elsewhere", async (_, id, code) => {
    routes["GET /api/systems/1"] = detail(household);
    routes["GET /api/systems/2"] = detail(shed);
    routes[`PUT /api/systems/${id}`] = () => {
      routes["GET /api/systems/1"] = detail({ ...household, archived_at: archivedAt, version: 2 });
      return refusal(409, code, "Synthetic.")();
    };
    const user = open(`/systems/${id}`);
    await heading(id === 1 ? "Sample household" : "Sample shed");

    await user.type(field("Name"), " unsaved{Enter}");

    await says("archived elsewhere, so your edit wasn't saved");
    expect(status()).toHaveTextContent("still shown here, unsaved");
    expect(status()).not.toHaveTextContent("save again");
    noButton("Save");
    expect((field("Name") as HTMLInputElement).value).toMatch(/ unsaved$/);
  });

  it("shows 422 messages beside each field and focuses the first", async () => {
    stubHousehold();
    routes["PUT /api/systems/1"] = invalid(
      ["description", "Use 2000 characters or fewer."],
      ["name", "Enter a name."],
    );
    const user = open("/systems/1");
    await heading("Sample household");

    await user.click(button("Save"));

    await waitFor(() => expect(field("Name")).toHaveAccessibleDescription("Enter a name."));
    expect(field("Description")).toHaveAccessibleDescription("Use 2000 characters or fewer.");
    expect(field("Name")).toHaveFocus();
  });

  it("focuses the description when only it is wrong", async () => {
    stubHousehold();
    routes["PUT /api/systems/1"] = invalid(["description", "Synthetic sentence."]);
    const user = open("/systems/1");
    await heading("Sample household");

    await user.click(button("Save"));

    await waitFor(() => expect(field("Description")).toHaveFocus());
  });

  it("loads again after a stale save, keeps the edits and doesn't repeat it", async () => {
    stubHousehold();
    routes["PUT /api/systems/1"] = () => {
      stubHousehold({ ...household, description: "Changed elsewhere.", version: 5 });
      return refusal(409, "stale_write", "This changed elsewhere. Load it again.")();
    };
    const user = open("/systems/1");
    await heading("Sample household");
    await user.clear(field("Name"));
    await user.type(field("Name"), "Sample home{Enter}");

    await says("it wasn't saved. Your edits are kept");
    expect(field("Name")).toHaveValue("Sample home");
    expect(field("Description")).toHaveValue("Changed elsewhere.");
    expect(writes()).toHaveLength(1);

    await user.click(button("Save"));
    await waitFor(() => expect(writes()).toHaveLength(2));
    expect(writes()[1]![1]).toEqual({
      expected_version: 5,
      name: "Sample home",
      description: "Changed elsewhere.",
    });
  });

  it("loads again and tells the owner after a stale change of another kind", async () => {
    stubHousehold();
    routes["POST /api/systems/1/archive"] = () => {
      stubHousehold({ ...household, name: "Renamed elsewhere", version: 2 });
      return refusal(409, "stale_write", "This changed elsewhere. Load it again.")();
    };
    const user = open("/systems/1");
    await heading("Sample household");

    await user.click(button("Archive"));
    await user.click(button("Confirm archive"));

    await says("nothing was saved. It's loaded again.");
    expect(await heading("Renamed elsewhere")).toBeInTheDocument();
    expect(button("Archive")).toHaveFocus();
  });

  it("doesn't claim a stale change was loaded again when the load fails", async () => {
    stubHousehold();
    routes["PUT /api/systems/1"] = () => {
      routes["GET /api/systems/1"] = () => new Response("", { status: 500 });
      return refusal(409, "stale_write", "This changed elsewhere. Load it again.")();
    };
    const user = open("/systems/1");
    await heading("Sample household");

    await user.click(button("Save"));

    await says("Couldn't load this (status 500).");
  });

  it("says when a change got no answer", async () => {
    stubHousehold();
    const user = open("/systems/1");
    await heading("Sample household");

    await user.click(button("Save"));

    await says("Couldn't reach MILES. The change may not have been saved.");
  });

  it("asks before archiving, with focus on cancel", async () => {
    stubHousehold();
    const user = open("/systems/1");
    await heading("Sample household");
    button("Archive").focus();

    await user.keyboard("{Enter}");

    expect(button("Cancel")).toHaveFocus();
    expect(button("Confirm archive")).toBeInTheDocument();
    noButton("Archive");

    await user.keyboard("{Enter}");

    expect(button("Archive")).toHaveFocus();
    noButton("Confirm archive");
    expect(writes()).toEqual([]);
  });

  it("ignores a held Enter on the archive buttons", async () => {
    stubHousehold();
    const user = open("/systems/1");
    await heading("Sample household");

    const repeat = new KeyboardEvent("keydown", {
      key: "Enter",
      repeat: true,
      bubbles: true,
      cancelable: true,
    });
    button("Archive").dispatchEvent(repeat);
    expect(repeat.defaultPrevented).toBe(true);

    await user.click(button("Archive"));
    expect(button("Cancel")).toHaveFocus();
  });

  it("archives on confirm, then unarchives, keeping focus on the button", async () => {
    stubHousehold();
    const archived = { ...household, is_active: false, archived_at: archivedAt, version: 2 };
    routes["POST /api/systems/1/archive"] = () => {
      stubHousehold(archived, []);
      return json(archived);
    };
    routes["POST /api/systems/1/unarchive"] = () => {
      stubHousehold({ ...household, version: 3 });
      return json({ ...household, version: 3 });
    };
    const user = open("/systems/1");
    await heading("Sample household");
    await user.type(field("Name"), " unsaved");

    await user.click(button("Archive"));
    await user.click(button("Confirm archive"));

    await says("Archived.");
    expect(button("Unarchive")).toHaveFocus();
    expect(field("Name")).toHaveValue("Sample household");
    expect(field("Name")).toHaveAttribute("readonly");
    expect(field("Description")).toHaveAttribute("readonly");
    noButton("Save");
    noButton("Set as active time system");
    noButton("Add sub-system");

    await user.type(field("Name"), "{Enter}");
    await user.click(button("Unarchive"));

    await says("Unarchived.");
    expect(button("Archive")).toHaveFocus();
    expect(linkTo("Sample shed")).toBeInTheDocument();
    expect(writes()).toEqual([
      ["POST /api/systems/1/archive", { expected_version: 1 }],
      ["POST /api/systems/1/unarchive", { expected_version: 2 }],
    ]);
  });

  it("shows why the active system can't be archived", async () => {
    stubHousehold();
    routes["POST /api/systems/1/archive"] = refusal(
      409,
      "system_is_active",
      "The active time system can't be archived.",
    );
    const user = open("/systems/1");
    await heading("Sample household");

    await user.click(button("Archive"));
    await user.click(button("Confirm archive"));

    await says("The active time system can't be archived.");
    expect(button("Archive")).toHaveFocus();
    expect(requests("GET /api/systems/1")).toBe(2);
  });

  it("clears and sets the active time system", async () => {
    stubHousehold();
    routes["PUT /api/active-system"] = (body) => json(body);
    const user = open("/systems/1");
    await heading("Sample household");
    expect(main().getByText("active time system")).toBeInTheDocument();
    expect(main().getByText(HELP)).toBeInTheDocument();

    await user.click(button("Clear active time system"));

    await says("The active time system is cleared.");
    expect(main().queryByText("active time system")).not.toBeInTheDocument();

    await user.click(button("Set as active time system"));

    await says("This is now the active time system.");
    expect(button("Clear active time system")).toHaveFocus();
    expect(writes()).toEqual([
      ["PUT /api/active-system", { system_id: null }],
      ["PUT /api/active-system", { system_id: 1 }],
    ]);
  });

  it("adds a sub-system with a name and Enter", async () => {
    stubHousehold(household, []);
    routes["POST /api/systems"] = () => {
      stubHousehold();
      return json(shed, 201);
    };
    const user = open("/systems/1");
    await heading("Sample household");

    await user.type(field("New sub-system name"), "Sample shed{Enter}");

    await says("Created Sample shed.");
    expect(linkTo("Sample shed")).toBeInTheDocument();
    expect(field("New sub-system name")).toHaveValue("");
    expect(writes()).toEqual([["POST /api/systems", { name: "Sample shed", parent_id: 1 }]]);
  });

  it("shows a sub-system's 422 beside its own name field", async () => {
    stubHousehold();
    routes["POST /api/systems"] = invalid(["name", "Enter a name."]);
    const user = open("/systems/1");
    await heading("Sample household");

    await user.type(field("New sub-system name"), "{Enter}");

    await waitFor(() =>
      expect(field("New sub-system name")).toHaveAccessibleDescription("Enter a name."),
    );
    expect(field("New sub-system name")).toHaveFocus();
    expect(field("Name")).not.toHaveAttribute("aria-invalid");
  });

  it("offers no active time system or sub-systems on a sub-system", async () => {
    routes["GET /api/systems/2"] = detail(shed);
    routes["GET /api/systems/1"] = detail(household, [shed]);
    open("/systems/2");

    await heading("Sample shed");
    expect(linkTo("Sample household")).toHaveAttribute("href", "/systems/1");
    noButton("Set as active time system");
    noButton("Add sub-system");
    expect(button("Archive")).toBeInTheDocument();
  });

  it("is read-only under an archived parent, with nothing to archive", async () => {
    routes["GET /api/systems/2"] = detail(shed);
    routes["GET /api/systems/1"] = detail({ ...household, archived_at: archivedAt });
    open("/systems/2");

    await heading("Sample shed");
    expect(main().getByText(/The system this is part of is archived/)).toBeInTheDocument();
    expect(field("Name")).toHaveAttribute("readonly");
    noButton("Save");
    noButton("Archive");
    noButton("Unarchive");
  });

  it.each(["99", "abc", "0", "1.5"])("says when there is no system %s", async (id) => {
    routes["GET /api/systems/99"] = refusal(404, "not_found", "No system has this id.");
    open(`/systems/${id}`);

    expect(await heading("System not found")).toHaveFocus();
    expect(sent.map(([request]) => request)).toEqual(
      id === "99" ? ["GET /api/systems/99"] : [],
    );
  });
});

describe("error boundary", () => {
  it.each([
    ["/systems", "GET /api/systems"],
    ["/systems/1", "GET /api/systems/1"],
  ])("keeps the app up when %s gets an answer of the wrong shape", async (path, request) => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    routes[request] = () => json({ system: household });
    open(path);

    expect(await heading("Something went wrong")).toBeInTheDocument();
    expect(main().getByRole("link", { name: "Reload the page" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Sections" })).toBeInTheDocument();
  });
});
