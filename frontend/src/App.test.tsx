import { readFileSync } from "node:fs";

import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useParams } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import indexHtml from "../index.html?raw";
import App from "./App";
import { sections as defaultSections, type Section } from "./sections/registry";
import { standInForModalDialogs } from "./test-dialogs";
import { stubFetchBesideTimer } from "./test-timer";

const withSynthetic: readonly Section[] = [
  ...defaultSections,
  {
    id: "synthetic",
    label: "Synthetic",
    path: "/synthetic",
    component: () => <h1>Synthetic section</h1>,
  },
];

const withSubPages: readonly Section[] = [
  ...defaultSections,
  {
    id: "parent",
    label: "Parent",
    path: "/parent",
    component: () => <h1>Parent section</h1>,
    routes: [{ path: ":itemId", component: () => <h1>Item {useParams().itemId}</h1> }],
  },
];

function renderApp(path: string, sections?: readonly Section[]) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App sections={sections} />
    </MemoryRouter>,
  );
}

const main = () => within(screen.getByRole("main"));
const nav = () => within(screen.getByRole("navigation", { name: "Sections" }));
const link = (name: string) => nav().getByRole("link", { name });

function expectNotFoundInsideFrame() {
  expect(main().getByRole("heading", { level: 1, name: "Page not found" })).toBeInTheDocument();
  expect(within(screen.getByRole("banner")).getByText("MILES")).toBeInTheDocument();
  for (const item of nav().getAllByRole("link")) {
    expect(item).not.toHaveAttribute("aria-current");
  }
}

const fetchMock = vi.fn<typeof fetch>();

// Home calls the backend on load. No test may make a real request.
beforeEach(() => {
  fetchMock.mockReset();
  fetchMock.mockImplementation(() => new Promise<Response>(() => {}));
  stubFetchBesideTimer(fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("App", () => {
  it("renders the MILES frame with Home in the navigation and the main area", () => {
    renderApp("/");
    expect(within(screen.getByRole("banner")).getByText("MILES")).toBeInTheDocument();
    expect(link("Home")).toHaveAttribute("href", "/");
    expect(link("Home")).toHaveAttribute("aria-current", "page");
    expect(main().getByRole("heading", { level: 1, name: "Home" })).toBeInTheDocument();
  });

  it("shows the backend's version from the API in the main area", async () => {
    const health = { status: "ok", name: "MILES", version: "0.1.0", db_revision: "abc123def456" };
    // A new Response for each request: a body can be read only once.
    fetchMock.mockImplementation(async () => new Response(JSON.stringify(health)));
    renderApp("/");
    expect(await main().findByText("0.1.0")).toBeInTheDocument();
  });

  it("navigates to a section added to the registry and marks it current", async () => {
    const user = userEvent.setup();
    renderApp("/", withSynthetic);
    expect(link("Synthetic")).not.toHaveAttribute("aria-current");

    await user.click(link("Synthetic"));

    expect(main().getByRole("heading", { name: "Synthetic section" })).toBeInTheDocument();
    expect(link("Synthetic")).toHaveAttribute("aria-current", "page");
    expect(link("Home")).not.toHaveAttribute("aria-current");
  });

  it("switches section with the keyboard, starting from the first Tab stop", async () => {
    const user = userEvent.setup();
    renderApp("/", withSynthetic);

    await user.tab();
    expect(link("Home")).toHaveFocus();
    await user.tab();
    expect(link("Chat")).toHaveFocus();
    await user.tab();
    expect(link("Calendar")).toHaveFocus();
    await user.tab();
    expect(link("Hours")).toHaveFocus();
    await user.tab();
    expect(link("Synthetic")).toHaveFocus();
    await user.keyboard("{Enter}");

    expect(main().getByRole("heading", { name: "Synthetic section" })).toBeInTheDocument();
  });

  it("renders a registered section when opened directly at its path", () => {
    renderApp("/synthetic", withSynthetic);
    expect(main().getByRole("heading", { name: "Synthetic section" })).toBeInTheDocument();
  });

  it("shows not-found inside the frame for an unknown path", () => {
    renderApp("/no-such-path");
    expect(link("Home")).toBeInTheDocument();
    expectNotFoundInsideFrame();
  });

  it("shows not-found, with no current link, for a path below a section", () => {
    renderApp("/synthetic/123", withSynthetic);
    expectNotFoundInsideFrame();
  });

  it("shows a section's sub-page and keeps the section's link current", () => {
    renderApp("/parent/123", withSubPages);
    expect(main().getByRole("heading", { name: "Item 123" })).toBeInTheDocument();
    expect(link("Parent")).toHaveAttribute("aria-current", "page");
    expect(link("Home")).not.toHaveAttribute("aria-current");
  });

  it("shows a section with sub-pages at its own path", () => {
    renderApp("/parent", withSubPages);
    expect(main().getByRole("heading", { name: "Parent section" })).toBeInTheDocument();
    expect(link("Parent")).toHaveAttribute("aria-current", "page");
  });

  it("shows not-found, with the link still current, for an unknown path below sub-pages", () => {
    renderApp("/parent/123/extra", withSubPages);
    expect(main().getByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    expect(link("Parent")).toHaveAttribute("aria-current", "page");
  });

  it("shows a message for a section that can't render, and the section links still work", async () => {
    // React reports what the boundary caught.
    vi.spyOn(console, "error").mockImplementation(() => {});
    const user = userEvent.setup();
    const broken: Section = {
      id: "broken",
      label: "Broken",
      path: "/broken",
      component: () => {
        throw new Error("synthetic render failure");
      },
    };
    renderApp("/broken", [...withSynthetic, broken]);

    expect(main().getByRole("alert")).toHaveTextContent("Something went wrong");
    expect(main().getByRole("link", { name: "Reload the page" })).toBeInTheDocument();
    expect(link("Broken")).toHaveAttribute("aria-current", "page");

    link("Synthetic").focus();
    await user.keyboard("{Enter}");
    expect(main().getByRole("heading", { name: "Synthetic section" })).toBeInTheDocument();
    expect(main().queryByRole("alert")).not.toBeInTheDocument();

    await user.click(link("Broken"));
    expect(main().getByRole("alert")).toHaveTextContent("Something went wrong");
  });

  it("registers Home, Chat, Calendar, Hours, then Systems, the one with sub-pages", () => {
    expect(defaultSections.map(({ id, label, path }) => ({ id, label, path }))).toEqual([
      { id: "home", label: "Home", path: "/" },
      { id: "chat", label: "Chat", path: "/chat" },
      { id: "calendar", label: "Calendar", path: "/calendar" },
      { id: "hours", label: "Hours", path: "/hours" },
      { id: "systems", label: "Systems", path: "/systems" },
    ]);
    expect(
      defaultSections.flatMap(({ id, routes = [] }) => routes.map(({ path }) => `${id}/${path}`)),
    ).toEqual([
      "systems/:systemId",
      "systems/:systemId/primitives/new/:kind",
      "systems/:systemId/primitives/:primitiveId",
    ]);
  });

  it("leaves Systems out of the header, and still opens it by its address", () => {
    renderApp("/systems");

    const header = within(screen.getByRole("navigation", { name: "Sections" }));
    expect(header.getAllByRole("link").map((each) => each.textContent)).toEqual([
      "Home",
      "Chat",
      "Calendar",
      "Hours",
    ]);
    expect(main().getByRole("heading", { level: 1, name: "Systems" })).toBeInTheDocument();
  });

  it("has no Go to Systems row in the shortcut help", async () => {
    const restore = standInForModalDialogs();
    const user = userEvent.setup();
    renderApp("/");

    await user.keyboard("?");

    const help = within(screen.getByRole("dialog"));
    expect(help.getByText("Go to Hours")).toBeInTheDocument();
    expect(help.queryByText("Go to Systems")).not.toBeInTheDocument();
    restore();
  });

  it("opens the Calendar section from the navigation", async () => {
    const user = userEvent.setup();
    renderApp("/");

    await user.click(link("Calendar"));

    expect(main().getByRole("heading", { level: 1, name: "Calendar" })).toBeInTheDocument();
    expect(link("Calendar")).toHaveAttribute("aria-current", "page");
  });

  it("sets the document title to MILES", () => {
    expect(indexHtml).toContain("<title>MILES</title>");
  });

  it("paints the first frame in the stylesheet's background colour", () => {
    // Read from disk: vitest replaces imported stylesheets with empty ones.
    const styles = readFileSync("src/styles.css", "utf8");
    const background = /--color-bg: (#[0-9a-f]{6});/.exec(styles)?.[1];
    expect(background).toBeDefined();
    expect(indexHtml).toContain(`background: ${background};`);
  });
});
