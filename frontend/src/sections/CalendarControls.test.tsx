import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useAskReason } from "../activity/reason";
import App from "../App";
import type { CalendarEvent } from "../api/calendar";
import { calendarStatus } from "../calendar/test-status";
import { standInForModalDialogs } from "../test-dialogs";
import { stubFetchBesideTimer } from "../test-timer";
import Calendar from "./Calendar";
import type { Section } from "./registry";

// Keyboard only, through the whole app.

const fetchMock = vi.fn<typeof fetch>();

function answer(body: unknown) {
  return new Response(JSON.stringify(body));
}

/** Answers both routes, echoing the asked range as the backend does. */
function serve(events: unknown = [], today = "2031-04-01") {
  fetchMock.mockImplementation(async (input) => {
    const url = new URL(String(input), "http://127.0.0.1");
    if (url.pathname === "/api/calendar/status") {
      return answer(calendarStatus({ today }));
    }
    const start = url.searchParams.get("start");
    return answer({ today, start, end: url.searchParams.get("end"), events });
  });
}

const lastRequest = () =>
  fetchMock.mock.calls
    .map(([input]) => String(input))
    .filter((url) => url.startsWith("/api/calendar/events"))
    .at(-1);
const range = (start: string, end: string) => `/api/calendar/events?start=${start}&end=${end}`;

let search = "";
function Location() {
  search = useLocation().search;
  return null;
}

function open(path = "/calendar") {
  const view = render(
    <MemoryRouter initialEntries={[path]}>
      <App />
      <Location />
    </MemoryRouter>,
  );
  return { user: userEvent.setup(), ...view };
}

const button = (name: string) => screen.getByRole("button", { name });
const title = (name: string) => screen.findByRole("heading", { level: 1, name });
// The shell has a status region of its own.
const status = () => within(screen.getByRole("main")).getByRole("status");

let restoreDialogs: () => void;

beforeEach(() => {
  restoreDialogs = standInForModalDialogs();
  fetchMock.mockReset();
  stubFetchBesideTimer(fetchMock);
});

afterEach(() => {
  restoreDialogs();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("Calendar controls", () => {
  // Alt N is the timer's, and N is also Calendar's key for the next range.
  it("leaves the timer's Alt chords alone", async () => {
    serve();
    const { user } = open("/calendar?date=2031-04-16");
    await title("14 to 20 April 2031");
    button("Next").focus();

    for (const key of ["s", "n", "o", "x"]) {
      await user.keyboard(`{Alt>}${key}{/Alt}`);
    }

    expect(search).toBe("?date=2031-04-16");
  });

  it("reaches every control by Tab, in order, with its key beside the label", async () => {
    serve();
    const { user } = open();
    await title("31 March to 6 April 2031");

    const controls = ["Day", "Week", "Previous", "Today", "Next", "Refresh"].map(button);
    controls[0]!.focus();
    for (const control of controls) {
      expect(control).toHaveFocus();
      await user.tab();
    }
    expect(screen.getByRole("link", { name: "Monday 31 March" })).toHaveFocus();
    expect(controls.map((c) => c.textContent)).toEqual([
      "Dayd", "Weekw", "Previousp", "Todayt", "Nextn", "Refreshr",
    ]);
    expect(controls.map((c) => c.getAttribute("aria-keyshortcuts"))).toEqual([
      "d", "w", "p", "t", "n", "r",
    ]);
    expect(controls.map((c) => c.getAttribute("aria-pressed"))).toEqual([
      "false", "true", null, null, null, null,
    ]);
  });

  it.each(["{Enter}", " "])("works every button with %j", async (press) => {
    serve();
    const { user } = open("/calendar?date=2031-04-16");
    await title("14 to 20 April 2031");
    const use = async (name: string) => {
      button(name).focus();
      await user.keyboard(press);
    };

    await use("Next");
    await title("21 to 27 April 2031");
    expect(search).toBe("?view=week&date=2031-04-23");
    await use("Previous");
    await title("14 to 20 April 2031");
    await use("Day");
    await title("Wednesday 16 April 2031");
    expect(button("Day")).toHaveAttribute("aria-pressed", "true");
    await use("Week");
    await title("14 to 20 April 2031");
    await use("Today");
    await title("31 March to 6 April 2031");
    expect(search).toBe("?view=week");
  });

  it("acts on each key, also with Caps Lock", async () => {
    serve();
    const { user } = open("/calendar?date=2031-04-16");
    await title("14 to 20 April 2031");
    button("Week").focus();

    await user.keyboard("d");
    await title("Wednesday 16 April 2031");
    expect(search).toBe("?view=day&date=2031-04-16");
    await user.keyboard("n");
    await title("Thursday 17 April 2031");
    await user.keyboard("p");
    await title("Wednesday 16 April 2031");
    await user.keyboard("W");
    await title("14 to 20 April 2031");
    await user.keyboard("t");
    await title("31 March to 6 April 2031");
    expect(lastRequest()).toBe(range("2031-03-31", "2031-04-07"));
  });

  it.each(["{Control>}n{/Control}", "{Alt>}n{/Alt}", "{Meta>}n{/Meta}", "{Shift>}N{/Shift}"])(
    "does nothing for %s",
    async (press) => {
      serve();
      const { user } = open("/calendar?date=2031-04-16");
      await title("14 to 20 April 2031");
      button("Week").focus();
      await user.keyboard(press);
      expect(search).toBe("?date=2031-04-16");
    },
  );

  it("works the keys wherever focus is on the screen", async () => {
    serve();
    const { user } = open("/calendar?date=2031-04-16");
    await title("14 to 20 April 2031");
    screen.getByRole("link", { name: "Calendar" }).focus();
    await user.keyboard("n");
    await title("21 to 27 April 2031");
    act(() => (document.activeElement as HTMLElement).blur());
    await user.keyboard("d");
    await title("Wednesday 23 April 2031");
  });

  it("shows the week for `w` straight after the palette opens Calendar", async () => {
    serve();
    const { user } = open("/");
    await user.keyboard("{Control>}k{/Control}go to cal{Enter}");
    await user.keyboard("w");
    expect(search).toBe("?view=week");
    await title("31 March to 6 April 2031");
    await user.keyboard("d");
    await title("Tuesday 1 April 2031");
    await user.keyboard("w");
    await title("31 March to 6 April 2031");
  });

  it("runs each action from the palette, as its button does", async () => {
    serve();
    const { user } = open("/calendar?date=2031-04-16");
    await title("14 to 20 April 2031");
    const run = (label: string) => user.keyboard(`{Control>}k{/Control}${label}{Enter}`);

    await run("Show the day");
    await title("Wednesday 16 April 2031");
    await run("Show the next");
    await title("Thursday 17 April 2031");
    await run("Show the previous");
    await title("Wednesday 16 April 2031");
    await run("Show the week");
    await title("14 to 20 April 2031");
    await run("Show today");
    await title("31 March to 6 April 2031");
    fetchMock.mockClear();
    await run("Refresh the calendar");
    expect(
      fetchMock.mock.calls.filter(([url, init]) => init?.method === "POST" && String(url).includes("refresh")),
    ).toHaveLength(1);
  });

  it("lists the six keys in the help on Calendar, and on no other screen", async () => {
    serve();
    const { user } = open("/calendar");
    await title("31 March to 6 April 2031");
    const rows = async () => {
      await user.keyboard("?");
      const help = screen.getByRole("dialog", { name: "Keyboard shortcuts" });
      const text = within(help).getAllByRole("listitem").map((row) => row.textContent);
      await user.click(within(help).getByRole("button", { name: /Close/ }));
      return text;
    };
    const calendar = [
      "Show the dayD",
      "Show the weekW",
      "Show the previous day or weekP",
      "Show todayT",
      "Show the next day or weekN",
      "Refresh the calendarR",
    ];
    expect((await rows()).slice(-6)).toEqual(calendar);

    for (const [name, path] of [["Home", "/"], ["Hours", "/hours"]] as const) {
      await user.click(screen.getByRole("link", { name }));
      const listed = await rows();
      expect(listed, path).toContain("Log a lapseL");
      expect(listed.filter((row) => calendar.includes(row!)), path).toEqual([]);
    }
  });

  it("does nothing behind a modal dialog, and leaves typing alone", async () => {
    serve();
    const { user } = open("/calendar?date=2031-04-16");
    await title("14 to 20 April 2031");
    await user.keyboard("l");
    const dialog = screen.getByRole("dialog", { name: "Log a lapse" });
    await user.keyboard("nd");
    fireEvent.keyDown(document.body, { key: "n" });
    expect(search).toBe("?date=2031-04-16");
    expect(dialog).toBeInTheDocument();
  });

  it("gives the reason prompt its keys first, `n` included", async () => {
    // No feature on Calendar asks for a reason yet, so a button beside it does.
    function Asking() {
      const askReason = useAskReason();
      return (
        <>
          <button type="button" onClick={() => askReason(7)}>
            Skip
          </button>
          <Calendar />
        </>
      );
    }
    const sections: readonly Section[] = [
      { id: "calendar", label: "Calendar", path: "/calendar", component: Asking },
    ];
    serve();
    render(
      <MemoryRouter initialEntries={["/calendar?date=2031-04-16"]}>
        <App sections={sections} />
        <Location />
      </MemoryRouter>,
    );
    const user = userEvent.setup();
    await title("14 to 20 April 2031");

    await user.click(button("Skip"));
    button("Week").focus();
    await user.keyboard("n");
    const note = screen.getByRole("textbox", { name: "Note" });
    expect(note).toHaveFocus();
    await user.keyboard("dwptn");
    expect(note).toHaveValue("dwptn");
    expect(search).toBe("?date=2031-04-16");

    await user.keyboard("{Escape}");
    await user.keyboard("n");
    await title("21 to 27 April 2031");
  });

  it("acts once for a held key", async () => {
    serve();
    open("/calendar?date=2031-04-16");
    await title("14 to 20 April 2031");
    fireEvent.keyDown(document.body, { key: "n", repeat: true });
    expect(search).toBe("?date=2031-04-16");
  });

  it.each([
    ["day", "2031-04-30", "n", "2031-05-01", "2031-05-02"],
    ["day", "2031-05-01", "p", "2031-04-30", "2031-05-01"],
    ["day", "2031-12-31", "n", "2032-01-01", "2032-01-02"],
    ["day", "2032-01-01", "p", "2031-12-31", "2032-01-01"],
    ["week", "2031-04-28", "n", "2031-05-05", "2031-05-12"],
    ["week", "2031-12-31", "n", "2032-01-05", "2032-01-12"],
    ["week", "2032-01-06", "p", "2031-12-29", "2032-01-05"],
  ])("moves a %s from %s with %s, and reloads to the same view", async (view, from, key, start, end) => {
    serve();
    const first = open(`/calendar?view=${view}&date=${from}`);
    await screen.findAllByText("No events");
    button("Today").focus();
    await first.user.keyboard(key);
    await vi.waitFor(() => expect(lastRequest()).toBe(range(start, end)));
    await vi.waitFor(() => expect(status().textContent).not.toContain("Loading"));
    const reached = { search, title: screen.getByRole("heading", { level: 1 }).textContent };

    first.unmount();
    fetchMock.mockClear();
    open(`/calendar${reached.search}`);
    await title(reached.title!);
    expect(lastRequest()).toBe(range(start, end));
  });

  it("steps from the server's today when the URL has no date, and waits until it's known", async () => {
    let finish = () => {};
    serve();
    fetchMock.mockImplementationOnce(
      () => new Promise<Response>((resolve) => (finish = () => resolve(answer(calendarStatus())))),
    );
    const { user } = open("/calendar?view=day");
    button("Next").focus();
    await user.keyboard("n{Enter}p");
    expect(search).toBe("?view=day");

    finish();
    await title("Tuesday 1 April 2031");
    await user.keyboard("n");
    await title("Wednesday 2 April 2031");
  });

  it("opens a day with Tab and Enter on its heading, and keeps the keys working", async () => {
    serve();
    const { user } = open();
    await title("31 March to 6 April 2031");
    button("Refresh").focus();
    await user.tab();
    await user.tab();
    expect(screen.getByRole("link", { name: "Tuesday 1 April · today" })).toHaveFocus();
    await user.keyboard("{Enter}");

    await title("Tuesday 1 April 2031");
    expect(search).toBe("?view=day&date=2031-04-01");
    expect(button("Day")).toHaveFocus();
    await user.keyboard("n");
    await title("Wednesday 2 April 2031");
  });

  it("keeps focus on a day heading when the week changes, and moves it when the view does", async () => {
    serve();
    const { user } = open();
    await title("31 March to 6 April 2031");
    screen.getByRole("link", { name: "Friday 4 April" }).focus();
    await user.keyboard("n");
    await title("7 to 13 April 2031");
    expect(screen.getByRole("link", { name: "Friday 11 April" })).toHaveFocus();

    await user.keyboard("d");
    await title("Tuesday 8 April 2031");
    expect(button("Day")).toHaveFocus();
  });

  it("keeps focus on the pressed button, says it is loading, then announces the range", async () => {
    serve();
    const { user } = open();
    await title("31 March to 6 April 2031");
    const region = status();
    expect(region).toBeEmptyDOMElement();

    let finish = () => {};
    fetchMock.mockImplementationOnce(
      () =>
        new Promise<Response>((resolve) => {
          finish = () =>
            resolve(
              answer({ today: "2031-04-01", start: "2031-04-08", end: "2031-04-15", events: [] }),
            );
        }),
    );
    button("Next").focus();
    await user.keyboard("{Enter}");
    expect(region).toHaveTextContent("Loading…");
    // The old week stays meanwhile.
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("31 March to 6 April 2031");

    finish();
    await title("7 to 13 April 2031");
    expect(button("Next")).toHaveFocus();
    expect(status()).toBe(region);
    expect(region).toHaveTextContent(/^7 to 13 April 2031$/);
  });

  it("recovers from data that can't be shown once another range loads", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    serve(null);
    const { user } = open("/calendar?date=2031-04-01");
    expect(await screen.findByRole("alert")).toHaveTextContent("This page couldn't be shown.");

    serve([]);
    button("Next").focus();
    await user.keyboard("{Enter}");
    await title("7 to 13 April 2031");
    await vi.waitFor(() => expect(screen.queryByRole("alert")).not.toBeInTheDocument());
    expect(screen.getAllByText("No events")).toHaveLength(7);
  });

  it("recovers from an answer that breaks the whole section when the address changes", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    // The events, asked for first, are unreadable; the status is fine.
    serve();
    fetchMock.mockResolvedValueOnce(answer(null));
    const { user } = open("/calendar?date=2031-04-01");
    expect(await screen.findByRole("alert")).toBeInTheDocument();

    serve([]);
    screen.getByRole("link", { name: "Calendar" }).focus();
    await user.keyboard("{Enter}");
    await title("31 March to 6 April 2031");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});

describe("Calendar day", () => {
  let id = 1;
  const event = (fields: Partial<CalendarEvent>): CalendarEvent => ({
    id: id++,
    source: "google",
    workspace: "work",
    calendar_name: "Invented team",
    title: "Invented event",
    location: "",
    description: "not shown",
    all_day: false,
    start: "2031-04-01T09:00:00+13:00",
    end: "2031-04-01T10:00:00+13:00",
    shows_as: "busy",
    response: "none",
    ...fields,
  });

  it("shows one day with every detail, all-day events first", async () => {
    serve([
      event({ title: "Planning", location: "Invented room", response: "tentative" }),
      event({
        title: "",
        workspace: "personal",
        calendar_name: "",
        shows_as: "free",
        start: "2031-03-31T22:00:00+13:00",
        end: "2031-04-01T02:00:00+13:00",
      }),
      event({ title: "Late", start: "2031-04-01T23:00:00+13:00", end: "2031-04-02T01:30:00+13:00" }),
      event({ title: "To midnight", start: "2031-04-01T23:30:00+13:00", end: "2031-04-02T00:00:00+13:00" }),
      event({ title: "Holiday", all_day: true, start: "2031-04-01", end: "2031-04-03" }),
    ]);
    open("/calendar?view=day&date=2031-04-01");
    await title("Tuesday 1 April 2031");

    expect(lastRequest()).toBe(range("2031-04-01", "2031-04-02"));
    const day = within(screen.getByRole("region", { name: "Tuesday 1 April 2031" }));
    expect(day.getAllByRole("listitem").map((row) => row.textContent)).toEqual([
      "all dayHolidayInvented teamwork",
      "09:00 to 10:00PlanningInvented roomInvented teamworktentative",
      "until 02:00(no title)from 22:00 on Monday 31 Marchpersonalfree",
      "23:00 to 01:30 on Wednesday 2 AprilLateInvented teamwork",
      "23:30 to 00:00To midnightInvented teamwork",
    ]);
    expect(day.getByText("today")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { level: 2 })).not.toBeInTheDocument();
  });

  it.each([
    ["a middle day", "2031-04-02", "2031-04-03T14:00", "until 14:00 on Thursday 3 April"],
    ["the last day", "2031-04-03", "2031-04-03T14:00", "until 14:00"],
    ["a middle day before a midnight end", "2031-04-02", "2031-04-04T00:00", "until 00:00 on Friday 4 April"],
    ["the last day before a midnight end", "2031-04-03", "2031-04-04T00:00", "until 00:00"],
  ])("says when a long event ends, on %s", async (_, date, end, label) => {
    serve([
      event({ title: "Retreat", start: "2031-04-01T10:00:00+13:00", end: `${end}:00+13:00` }),
    ]);
    open(`/calendar?view=day&date=${date}`);
    await screen.findByText("Retreat");
    const row = screen.getByText("Retreat").closest("li")!;
    expect(row.textContent).toBe(`${label}Retreatfrom 10:00 on Tuesday 1 AprilInvented teamwork`);
  });

  it("says when a day is empty, and doesn't call another day today", async () => {
    serve([]);
    open("/calendar?view=day&date=2031-04-02");
    await title("Wednesday 2 April 2031");
    expect(screen.getByText("No events")).toBeInTheDocument();
    expect(screen.queryByText("today")).not.toBeInTheDocument();
  });
});
