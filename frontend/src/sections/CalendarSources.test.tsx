import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Commands } from "../actions/Commands";
import { actions } from "../actions/registry";
import type { CalendarStatus, SourceState, SourceStatus } from "../api/calendar";
import { calendarStatus, icloudStatus, sourceStatus } from "../calendar/test-status";
import Calendar from "./Calendar";
import { sections } from "./registry";

// The source lines, refresh, polling and freshness messages, with fake timers.

const fetchMock = vi.fn<typeof fetch>();

let status: CalendarStatus;
let title: string;
let visibility: DocumentVisibilityState;

const json = (body: unknown, code = 200) => new Response(JSON.stringify(body), { status: code });

function serve(input: RequestInfo | URL, init?: RequestInit): Response {
  const url = new URL(String(input), "http://127.0.0.1");
  if (url.pathname === "/api/calendar/status") {
    return json(status);
  }
  if (url.pathname === "/api/calendar/refresh" && init?.method === "POST") {
    return json({ ...status, started: true }, 202);
  }
  const start = url.searchParams.get("start")!;
  const events = [
    {
      id: 1,
      source: "google",
      workspace: "work",
      calendar_name: "Invented",
      title,
      location: "",
      description: "",
      all_day: true,
      start,
      end: url.searchParams.get("end"),
      shows_as: "busy",
      response: "none",
    },
  ];
  return json({ today: status.today, start, end: url.searchParams.get("end"), events });
}

const calls = (path: string) =>
  fetchMock.mock.calls.filter(([input]) => String(input).startsWith(`/api/calendar/${path}`))
    .length;
const statusCalls = () => calls("status");
const eventCalls = () => calls("events");
const refreshCalls = () => calls("refresh");

const pass = (ms = 0) => act(() => vi.advanceTimersByTimeAsync(ms));

async function open(path = "/calendar?view=day&date=2031-04-01") {
  const view = render(
    <MemoryRouter initialEntries={[path]}>
      <Calendar />
      {/* The keys are the registry's, so its listener is needed. */}
      <Commands sections={sections} actions={actions} />
    </MemoryRouter>,
  );
  await pass();
  return view;
}

async function see(state: DocumentVisibilityState) {
  visibility = state;
  fireEvent(document, new Event("visibilitychange"));
  await pass();
}

const button = () => screen.getByRole("button", { name: "Refresh" });
const region = () => screen.getByRole("status");
const heading = () => screen.getByRole("heading", { level: 1 }).textContent;
const lines = () =>
  within(screen.getByRole("list", { name: "Calendar sources" }))
    .getAllByRole("listitem")
    .map((item) => [item.textContent, item.hasAttribute("data-attention")] as const);
const uncovered = () => screen.queryByText(/haven't been fetched/);
const unconnected = () => screen.queryByRole("heading", { name: "No calendar is connected" });

const oneSource = (fields: Partial<SourceStatus>, pulling = false) => {
  status = calendarStatus({ pulling, sources: [sourceStatus(fields), icloudStatus()] });
};

beforeEach(() => {
  vi.useFakeTimers();
  status = calendarStatus();
  title = "Before";
  visibility = "visible";
  vi.spyOn(document, "visibilityState", "get").mockImplementation(() => visibility);
  fetchMock.mockReset();
  fetchMock.mockImplementation(async (input, init) => serve(input, init));
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("Calendar source lines", () => {
  const at = "updated 08:12";
  const guide = "see docs/setup/calendar-credentials.md";

  it.each<[SourceState, Partial<SourceStatus>, boolean, string, boolean]>([
    ["ok", {}, false, at, false],
    ["ok", {}, true, at, false],
    ["signing_in", {}, false, `waiting for the Google sign-in · ${at}`, false],
    ["never_pulled", { last_success_at: null }, true, "fetching for the first time", false],
    ["never_pulled", { last_success_at: null }, false, "not fetched yet", true],
    ["needs_sign_in", {}, false, `needs a Google sign-in · ${at}`, true],
    ["partial", {}, false, `some calendars couldn't be read · ${at}`, true],
    ["auth_failed", {}, false, `the sign-in was refused · ${at}`, true],
    ["unreachable", {}, false, `couldn't reach it · ${at}`, true],
    ["rejected", {}, false, `the request was refused or the answer couldn't be read · ${at}`, true],
    ["storage_failed", {}, false, `couldn't save what was fetched · ${at}`, true],
    [
      "ok",
      { sign_in_failed: true },
      false,
      `the last sign-in didn't finish · ${at}`,
      false,
    ],
    [
      "needs_sign_in",
      { sign_in_failed: true, last_success_at: null },
      false,
      "needs a Google sign-in · the last sign-in didn't finish",
      true,
    ],
    [
      "not_configured",
      { missing: ["google_oauth_client.json"], reason: "missing", last_success_at: null },
      false,
      `not set up: google_oauth_client.json missing · ${guide}`,
      true,
    ],
    [
      "not_configured",
      { missing: ["google_oauth_client.json"], reason: "invalid", last_success_at: null },
      false,
      `not set up: google_oauth_client.json isn't a valid Desktop client file · ${guide}`,
      true,
    ],
    [
      "not_configured",
      { missing: ["google_oauth_client.json"], reason: "unsafe_private_dir" },
      false,
      "not set up: the private folder isn't a safe place for google_oauth_client.json · " +
        `${at} · ${guide}`,
      true,
    ],
  ])("words %s %j (pulling %s)", async (state, fields, pulling, words, attention) => {
    oneSource({ state, ...fields }, pulling);
    await open();
    expect(lines()).toEqual([
      [`work · google · ${words}`, attention],
      [`personal · icloud · ${at}`, false],
    ]);
  });

  it("names both missing iCloud variables", async () => {
    status = calendarStatus({
      sources: [
        sourceStatus(),
        icloudStatus({
          state: "not_configured",
          missing: ["MILES_ICLOUD_USERNAME", "MILES_ICLOUD_APP_PASSWORD"],
          reason: "missing",
          last_success_at: null,
        }),
      ],
    });
    await open();
    expect(lines()[1]![0]).toBe(
      "personal · icloud · not set up: MILES_ICLOUD_USERNAME and MILES_ICLOUD_APP_PASSWORD " +
        `missing · ${guide}`,
    );
  });

  it.each([
    ["2031-04-01T00:00:00+13:00", "updated 00:00"],
    ["2031-03-31T23:50:00+13:00", "updated 31 March 23:50"],
    ["2030-12-31T08:12:00+13:00", "updated 31 December 2030 08:12"],
  ])("dates an update that wasn't today: %s", async (last_success_at, words) => {
    oneSource({ last_success_at });
    await open();
    expect(lines()[0]![0]).toBe(`work · google · ${words}`);
  });
});

describe("Calendar refresh", () => {
  it.each(["r", "R", "click"])("starts one refresh with %s and follows it", async (how) => {
    await open();
    button().focus();
    const press = () =>
      how === "click" ? fireEvent.click(button()) : fireEvent.keyDown(button(), { key: how });
    status = calendarStatus({ pulling: true });

    press();
    press();
    await pass();
    press();
    expect(refreshCalls()).toBe(1);
    const [, init] = fetchMock.mock.calls.find(([input]) => String(input).endsWith("/refresh"))!;
    expect(init).toMatchObject({ method: "POST", body: "{}" });
    expect(region()).toHaveTextContent(/^Fetching…$/);

    const before = [statusCalls(), eventCalls()];
    await pass(1999);
    expect(statusCalls()).toBe(before[0]);
    await pass(1);
    expect(statusCalls()).toBe(before[0]! + 1);
    await pass(2000);
    expect(statusCalls()).toBe(before[0]! + 2);
    // The status only, while it pulls.
    expect(eventCalls()).toBe(before[1]);
    expect(screen.getByText("Before")).toBeInTheDocument();

    title = "After";
    status = calendarStatus({
      sources: [
        sourceStatus({ last_success_at: "2031-04-01T09:30:00+13:00" }),
        icloudStatus({ state: "unreachable" }),
      ],
    });
    await pass(2000);
    expect(eventCalls()).toBe(before[1]! + 1);
    expect(screen.getByText("After")).toBeInTheDocument();
    expect(lines()[0]![0]).toBe("work · google · updated 09:30");
    expect(button()).toHaveFocus();
    expect(region()).toHaveTextContent(
      "Finished fetching. work · google: updated 09:30. " +
        "personal · icloud: couldn't reach it · updated 08:12.",
    );

    const after = statusCalls();
    await pass(10_000);
    expect(statusCalls()).toBe(after);

    // It can be asked for again.
    press();
    await pass();
    expect(refreshCalls()).toBe(2);
  });

  it("loads the events again when the pull has ended by the time it answers", async () => {
    await open();
    title = "After";
    fireEvent.click(button());
    await pass();
    expect(screen.getByText("After")).toBeInTheDocument();
    expect(region()).toHaveTextContent("Finished fetching.");
  });

  it("says when a refresh couldn't be started, and lets it be tried again", async () => {
    await open();
    fetchMock.mockImplementationOnce(async () => json({}, 500));
    fireEvent.click(button());
    await pass();
    expect(region()).toHaveTextContent("Couldn't start a refresh.");

    fireEvent.click(button());
    await pass();
    expect(refreshCalls()).toBe(2);
    expect(region()).not.toHaveTextContent("Couldn't start a refresh.");
  });

  it("ignores a status asked for before the refresh that answers after it", async () => {
    await open();
    // The reload on focus gets its status only after the refresh has answered.
    let finish = () => {};
    const old = status;
    fetchMock.mockImplementationOnce(async (input, init) => serve(input, init));
    fetchMock.mockImplementationOnce(
      () => new Promise<Response>((resolve) => (finish = () => resolve(json(old)))),
    );
    fireEvent(window, new Event("focus"));
    status = calendarStatus({ pulling: true });
    fireEvent.click(button());
    await pass();
    const loads = eventCalls();
    finish();
    await pass();
    // The old answer doesn't look like the pull ending.
    expect(eventCalls()).toBe(loads);
    expect(region()).toHaveTextContent("Fetching…");
    const before = statusCalls();
    await pass(2000);
    expect(statusCalls()).toBe(before + 1);
  });
});

describe("Calendar polling and reloading", () => {
  it("polls while a source is signing in, past a failed poll, then loads the events", async () => {
    oneSource({ state: "signing_in" });
    await open();
    const before = eventCalls();
    fetchMock.mockImplementationOnce(async () => json({}, 500));
    await pass(2000);
    status = calendarStatus();
    title = "After";
    await pass(2000);
    expect(eventCalls()).toBe(before + 1);
    expect(screen.getByText("After")).toBeInTheDocument();
  });

  it("stops its timers while hidden, and loads at once when seen again", async () => {
    status = calendarStatus({ pulling: true });
    await open();
    await see("hidden");
    const before = fetchMock.mock.calls.length;
    await pass(20 * 60_000);
    expect(fetchMock.mock.calls.length).toBe(before);
    expect(vi.getTimerCount()).toBe(0);

    status = calendarStatus();
    title = "After";
    await see("visible");
    expect(screen.getByText("After")).toBeInTheDocument();
  });

  it("stops its timers and listeners when the section unmounts", async () => {
    status = calendarStatus({ pulling: true });
    const added = vi.spyOn(window, "addEventListener");
    const removed = vi.spyOn(window, "removeEventListener");
    const view = await open();
    view.unmount();
    const focus = added.mock.calls.filter(([type]) => type === "focus");
    expect(focus).toHaveLength(1);
    expect(removed).toHaveBeenCalledWith("focus", focus[0]![1]);
    const before = fetchMock.mock.calls.length;
    fireEvent(window, new Event("focus"));
    fireEvent(document, new Event("visibilitychange"));
    await pass(20 * 60_000);
    expect(fetchMock.mock.calls.length).toBe(before);
    expect(vi.getTimerCount()).toBe(0);
  });

  it("loads again on focus and every 5 minutes, without a word", async () => {
    await open();
    title = "On focus";
    fireEvent(window, new Event("focus"));
    expect(region()).toBeEmptyDOMElement();
    await pass();
    expect(screen.getByText("On focus")).toBeInTheDocument();

    const before = eventCalls();
    title = "Later";
    await pass(5 * 60_000 - 1);
    expect(eventCalls()).toBe(before);
    await pass(1);
    expect(eventCalls()).toBe(before + 1);
    expect(screen.getByText("Later")).toBeInTheDocument();
    expect(region()).toBeEmptyDOMElement();
  });

  it("moves the default week to a new today, and announces it", async () => {
    status = calendarStatus({ today: "2031-04-06" });
    await open("/calendar");
    expect(heading()).toBe("31 March to 6 April 2031");

    status = calendarStatus({ today: "2031-04-07" });
    await pass(5 * 60_000);
    expect(heading()).toBe("7 to 13 April 2031");
    expect(region()).toHaveTextContent("7 to 13 April 2031");
  });

  it("loads again for t with no date in the address, also after a failure", async () => {
    fetchMock.mockImplementationOnce(async () => json({}, 500));
    await open("/calendar?view=day");
    expect(region()).toHaveTextContent("Couldn't load the calendar.");

    fireEvent.keyDown(button(), { key: "t" });
    await pass();
    expect(heading()).toBe("Tuesday 1 April 2031");

    status = calendarStatus({ today: "2031-04-02" });
    fireEvent.keyDown(button(), { key: "t" });
    await pass();
    expect(heading()).toBe("Wednesday 2 April 2031");
  });
});

describe("Calendar outside the window", () => {
  const covered = (covered_start: string | null, covered_end: string | null) => ({
    covered_start,
    covered_end,
  });
  const none = covered(null, null);

  it.each([
    ["the whole week", covered("2031-03-31", "2031-04-07"), none, false],
    ["all but the first day", covered("2031-04-01", "2031-05-01"), none, true],
    ["all but the last day", covered("2031-03-01", "2031-04-06"), none, true],
    ["half each", covered("2031-03-01", "2031-04-03"), covered("2031-04-03", "2031-05-01"), false],
    ["nothing yet", none, none, true],
  ])("shows its line when not covered: %s", async (_, google, icloud, shown) => {
    status = calendarStatus({ sources: [sourceStatus(google), icloudStatus(icloud)] });
    await open("/calendar?date=2031-04-01");
    expect(uncovered() !== null).toBe(shown);
    if (shown) {
      expect(uncovered()).toHaveTextContent(
        "Some of these dates haven't been fetched. MILES pulls 1 March 2031 to 30 September 2031.",
      );
    }
  });
});

describe("Calendar with nothing connected", () => {
  const off = {
    state: "not_configured",
    reason: "missing",
    last_success_at: null,
    covered_start: null,
    covered_end: null,
  } as const;

  it("says so in place of the lists, naming what is missing", async () => {
    status = calendarStatus({
      sources: [
        sourceStatus({ ...off, missing: ["google_oauth_client.json"] }),
        icloudStatus({ ...off, missing: ["MILES_ICLOUD_APP_PASSWORD"] }),
      ],
    });
    await open();
    const card = within(unconnected()!.closest("section")!);
    expect(card.getAllByRole("listitem").map((item) => item.textContent)).toEqual([
      "work · google · not set up: google_oauth_client.json missing",
      "personal · icloud · not set up: MILES_ICLOUD_APP_PASSWORD missing",
    ]);
    expect(card.getByText(/docs\/setup\/calendar-credentials\.md/)).toBeInTheDocument();
    expect(screen.queryByText("Before")).not.toBeInTheDocument();
    expect(screen.queryByText("No events")).not.toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Calendar sources" })).not.toBeInTheDocument();
    expect(uncovered()).not.toBeInTheDocument();
    fireEvent.click(button());
    await pass();
    expect(region()).toHaveTextContent("No calendar is connected.");
  });

  it("doesn't say so while one source is set up", async () => {
    status = calendarStatus({
      sources: [sourceStatus({ ...off, missing: ["x"] }), icloudStatus()],
    });
    await open();
    expect(unconnected()).not.toBeInTheDocument();
    expect(screen.getByText("Before")).toBeInTheDocument();
  });

  it("shows no list until the status has arrived", async () => {
    let finish = () => {};
    fetchMock.mockImplementation(async (input, init) =>
      String(input).endsWith("/status")
        ? new Promise<Response>((resolve) => (finish = () => resolve(json(status))))
        : serve(input, init),
    );
    await open();
    expect(screen.queryByText("Before")).not.toBeInTheDocument();
    finish();
    await pass();
    expect(screen.getByText("Before")).toBeInTheDocument();
  });
});
