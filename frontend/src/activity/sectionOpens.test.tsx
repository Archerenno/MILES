import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { Link, MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import type { Section } from "../sections/registry";
import { stubFetchBesideTimer } from "../test-timer";

// Synthetic sections that make no requests of their own, so every call to `fetchMock` is a section
// open. The timer readout's request is kept apart.
const sections: readonly Section[] = [
  {
    id: "start",
    label: "Start",
    path: "/",
    component: () => <Link to="/no-such-path">Lose the way</Link>,
  },
  {
    id: "parent",
    label: "Parent",
    path: "/parent",
    component: () => (
      <>
        <h1>Parent section</h1>
        <Link to="/parent/1">First item</Link>
      </>
    ),
    routes: [
      {
        path: ":itemId",
        component: () => (
          <>
            <h1>Item</h1>
            <Link to="/parent/2">Next item</Link>
            <Link to="/parent/2/extra">Broken link</Link>
          </>
        ),
      },
    ],
  },
  {
    id: "nested",
    label: "Nested",
    path: "/parent/nested",
    component: () => <h1>Nested section</h1>,
  },
];

const fetchMock = vi.fn<typeof fetch>();
const consoleMethods = ["debug", "error", "info", "log", "trace", "warn"] as const;

function renderApp(path: string, { strict = false } = {}) {
  const app = (
    <MemoryRouter initialEntries={[path]}>
      <App sections={sections} />
    </MemoryRouter>
  );
  return render(strict ? <StrictMode>{app}</StrictMode> : app);
}

const posted = () =>
  fetchMock.mock.calls.map(
    ([, init]) => (JSON.parse(String(init?.body)) as { section: string }).section,
  );

const nav = () => within(screen.getByRole("navigation", { name: "Sections" }));

async function follow(name: string) {
  await userEvent.click(screen.getByRole("link", { name }));
}

const accepted = async () => new Response('{"id":1}', { status: 201 });

beforeEach(() => {
  fetchMock.mockReset();
  fetchMock.mockImplementation(accepted);
  stubFetchBesideTimer(fetchMock);
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("section opens", () => {
  it("posts the first section shown as JSON", () => {
    renderApp("/");

    expect(fetchMock).toHaveBeenCalledOnce();
    const [url, init] = fetchMock.mock.calls[0] ?? [];
    expect(url).toBe("/api/activity/section-opens");
    expect(init?.method).toBe("POST");
    expect(new Headers(init?.headers).get("Content-Type")).toBe("application/json");
    expect(init?.body).toBe('{"section":"start"}');
  });

  it("posts once per change of section, including a return", async () => {
    renderApp("/");
    await follow("Parent");
    await follow("Start");

    expect(posted()).toEqual(["start", "parent", "start"]);
  });

  it("posts nothing more for the current section's link or its sub-pages", async () => {
    renderApp("/parent");
    await follow("Parent");
    await follow("First item");
    await follow("Next item");
    expect(screen.getByRole("heading", { name: "Item" })).toBeInTheDocument();
    await follow("Parent");

    expect(posted()).toEqual(["parent"]);
  });

  it("counts a sub-page shown first as its section", () => {
    renderApp("/parent/1");

    expect(posted()).toEqual(["parent"]);
  });

  it("counts the section that is shown when another one's sub-page would also match", () => {
    renderApp("/parent/nested");

    expect(screen.getByRole("heading", { name: "Nested section" })).toBeInTheDocument();
    expect(posted()).toEqual(["nested"]);
  });

  it.each(["/Parent", "/parent/"])("counts %s, which shows the section", (path) => {
    renderApp(path);

    expect(posted()).toEqual(["parent"]);
  });

  it.each(["/no-such-path", "/parent/1/extra"])("posts nothing for not-found at %s", (path) => {
    renderApp(path);

    expect(screen.getByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("posts again only for a different section after the not-found page", async () => {
    renderApp("/");
    await follow("Lose the way");
    await userEvent.click(nav().getByRole("link", { name: "Start" }));
    expect(posted()).toEqual(["start"]);

    await follow("Lose the way");
    await follow("Parent");
    expect(posted()).toEqual(["start", "parent"]);
  });

  it("posts the first open once under StrictMode", () => {
    renderApp("/", { strict: true });

    expect(posted()).toEqual(["start"]);
  });

  it.each([
    ["no answer", () => Promise.reject(new TypeError("Failed to fetch"))],
    ["an error status", async () => new Response("{}", { status: 500 })],
    ["an answer that isn't JSON", async () => new Response("oops", { status: 201 })],
  ])("changes nothing and stays silent on %s", async (_name, answer) => {
    const spies = consoleMethods.map((method) => vi.spyOn(console, method));
    const unhandled = vi.fn();
    process.on("unhandledRejection", unhandled);
    fetchMock.mockImplementation(accepted);
    const working = renderApp("/parent");
    const expected = working.container.innerHTML;
    working.unmount();

    fetchMock.mockImplementation(answer);
    const { container } = renderApp("/parent");
    await act(() => new Promise((resolve) => setTimeout(resolve, 10)));
    process.off("unhandledRejection", unhandled);

    expect(container.innerHTML).toBe(expected);
    expect(unhandled).not.toHaveBeenCalled();
    for (const spy of spies) {
      expect(spy).not.toHaveBeenCalled();
    }
  });

  it("gives up on a hanging request after 5 seconds, silently", async () => {
    vi.useFakeTimers();
    const spies = consoleMethods.map((method) => vi.spyOn(console, method));
    fetchMock.mockImplementation(
      (_url, init) =>
        new Promise((_resolve, reject) => {
          init?.signal?.addEventListener("abort", () => reject(init.signal?.reason));
        }),
    );
    const { container } = renderApp("/parent");
    const before = container.innerHTML;
    const signal = fetchMock.mock.calls[0]?.[1]?.signal;

    await act(() => vi.advanceTimersByTimeAsync(4999));
    expect(signal?.aborted).toBe(false);
    await act(() => vi.advanceTimersByTimeAsync(1));

    expect(signal?.aborted).toBe(true);
    expect(container.innerHTML).toBe(before);
    for (const spy of spies) {
      expect(spy).not.toHaveBeenCalled();
    }
  });

  it("clears its timer once the request is answered", async () => {
    vi.useFakeTimers();
    renderApp("/parent");

    await act(() => vi.advanceTimersByTimeAsync(0));

    // The one left is the timer readout's minute reload.
    expect(vi.getTimerCount()).toBe(1);
  });
});
