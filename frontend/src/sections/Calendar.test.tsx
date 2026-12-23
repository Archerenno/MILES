import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { readFileSync } from "node:fs";
import { Link, MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CalendarEvent } from "../api/calendar";
import { calendarStatus } from "../calendar/test-status";
import Calendar from "./Calendar";

const fetchMock = vi.fn<typeof fetch>();

let nextId = 1;

function event(fields: Partial<CalendarEvent>): CalendarEvent {
  return {
    id: nextId++,
    source: "google",
    workspace: "work",
    calendar_name: "Invented",
    title: "Invented event",
    location: "",
    description: "",
    all_day: false,
    start: "2031-04-01T09:00:00+13:00",
    end: "2031-04-01T10:00:00+13:00",
    shows_as: "busy",
    response: "none",
    ...fields,
  };
}

const allDay = (title: string, start: string, end: string) =>
  event({ title, all_day: true, start, end });

function answer(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

/** Answers both routes, echoing the asked range as the backend does. */
function serve(events: unknown, today = "2031-04-01") {
  fetchMock.mockImplementation(async (input) => {
    const url = new URL(String(input), "http://127.0.0.1");
    if (url.pathname === "/api/calendar/status") {
      return answer(calendarStatus({ today }));
    }
    const start = url.searchParams.get("start");
    return answer({ today, start, end: url.searchParams.get("end"), events });
  });
}

const requests = () => fetchMock.mock.calls.map(([input]) => String(input));

function renderCalendar(path = "/calendar") {
  render(
    <MemoryRouter initialEntries={[path]}>
      <Link to="/calendar?date=2031-04-15">elsewhere</Link>
      <Link to="/calendar?date=2031-04-22">further</Link>
      <Calendar />
    </MemoryRouter>,
  );
}

const loaded = () => screen.findAllByRole("heading", { level: 2 });
const day = (name: RegExp) =>
  within(screen.getByRole("heading", { level: 2, name }).closest("section")!);
const rows = (name: RegExp) => day(name).queryAllByRole("listitem");
const texts = (name: RegExp) => rows(name).map((row) => row.textContent);
const weekTitle = () => screen.getByRole("heading", { level: 1 }).textContent;

beforeEach(() => {
  nextId = 1;
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("Calendar week", () => {
  it("shows the week holding the server's today, Monday to Sunday", async () => {
    serve([]);
    renderCalendar();
    const headings = await loaded();

    expect(requests()).toEqual([
      "/api/calendar/status",
      "/api/calendar/events?start=2031-03-31&end=2031-04-07",
    ]);
    expect(weekTitle()).toBe("31 March to 6 April 2031");
    expect(headings.map((h) => h.textContent)).toEqual([
      "Monday 31 March",
      "Tuesday 1 April · today",
      "Wednesday 2 April",
      "Thursday 3 April",
      "Friday 4 April",
      "Saturday 5 April",
      "Sunday 6 April",
    ]);
    const sections = headings.map((h) => h.closest("section")!);
    expect(sections.map((s) => s.hasAttribute("data-today"))).toEqual([
      false, true, false, false, false, false, false,
    ]);
    for (const section of sections) {
      expect(within(section).getByText("No events")).toBeInTheDocument();
      expect(within(section).queryByRole("list")).not.toBeInTheDocument();
    }
  });

  it.each([
    ["/calendar?view=week&date=2031-04-16", "14 to 20 April 2031"],
    ["/calendar?view=nonsense&date=2031-04-16", "14 to 20 April 2031"],
  ])("takes the week from the query string: %s", async (path, heading) => {
    serve([]);
    renderCalendar(path);
    await loaded();

    expect(requests()).toEqual([
      "/api/calendar/events?start=2031-04-14&end=2031-04-21",
      "/api/calendar/status",
    ]);
    expect(weekTitle()).toBe(heading);
    expect(screen.queryByText(/· today/)).not.toBeInTheDocument();
  });

  it("falls back to today for a date that isn't real", async () => {
    serve([]);
    renderCalendar("/calendar?date=2031-02-30");
    await loaded();
    expect(weekTitle()).toBe("31 March to 6 April 2031");
  });

  it("shows all-day events first, then timed ones in the API's order", async () => {
    serve([
      event({ title: "Night watch", start: "2031-03-31T22:00:00+13:00", end: "2031-04-01T02:00:00+13:00" }),
      allDay("Holiday", "2031-04-01", "2031-04-02"),
      event({ title: "Early", start: "2031-04-01T08:00:00+13:00", end: "2031-04-01T08:30:00+13:00" }),
      event({ title: "Later" }),
    ]);
    renderCalendar();
    await loaded();

    expect(texts(/Tuesday/)).toEqual([
      "all dayHolidaywork",
      "until 02:00Night watchwork",
      "08:00Earlywork",
      "09:00Laterwork",
    ]);
    expect(texts(/Monday/)).toEqual(["22:00Night watchwork"]);
    expect(day(/Monday/).getByRole("list")).toBeInTheDocument();
    expect(day(/Wednesday/).getByText("No events")).toBeInTheDocument();
  });

  it("repeats a spanning all-day event on each day it covers, not the exclusive end", async () => {
    serve([allDay("Trip", "2031-04-02", "2031-04-05")]);
    renderCalendar();
    await loaded();

    const covered = [/Monday/, /Tuesday/, /Wednesday/, /Thursday/, /Friday/, /Saturday/];
    expect(covered.map((name) => rows(name).length)).toEqual([0, 0, 1, 1, 1, 0]);
  });

  it("marks workspace, free, tentative and not answered, and names an untitled event", async () => {
    serve([
      event({ title: "", workspace: "personal" }),
      event({ title: "Held", shows_as: "free" }),
      event({ title: "Maybe", response: "tentative" }),
      event({ title: "Invite", response: "needs_action" }),
      event({ title: "Going", response: "accepted" }),
    ]);
    renderCalendar();
    await loaded();

    expect(texts(/Tuesday/)).toEqual([
      "09:00(no title)personal",
      "09:00Heldworkfree",
      "09:00Maybeworktentative",
      "09:00Inviteworknot answered",
      "09:00Goingwork",
    ]);
    expect(rows(/Tuesday/).map((row) => row.getAttribute("data-shows-as"))).toEqual([
      "busy", "free", "busy", "busy", "busy",
    ]);
  });

  it("renders event text as text, never HTML", async () => {
    const title = '<img src="x" onerror="alert(1)"><b>bold</b>';
    serve([event({ title })]);
    renderCalendar();
    await loaded();

    expect(screen.getByText(title)).toBeInTheDocument();
    expect(document.querySelector("img, b")).toBeNull();
  });
});

describe("Calendar loading", () => {
  it("says it is loading in a status region that stays mounted", async () => {
    fetchMock.mockReturnValue(new Promise<Response>(() => {}));
    renderCalendar();
    expect(screen.getByRole("status")).toHaveTextContent("Loading the calendar…");
    expect(weekTitle()).toBe("Calendar");
  });

  it.each([
    ["status", 1],
    ["events", 2],
  ])("says so when the first load of the %s fails", async (_, calls) => {
    serve([]);
    if (calls === 2) {
      fetchMock.mockResolvedValueOnce(answer(calendarStatus()));
    }
    fetchMock.mockResolvedValueOnce(answer({}, 500));
    renderCalendar();

    expect(await screen.findByText("Couldn't load the calendar.")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Couldn't load the calendar.");
    expect(screen.queryByText("No events")).not.toBeInTheDocument();
    expect(requests()).toHaveLength(calls);
  });

  it("treats an unusable today as a failed load", async () => {
    serve([], "soon");
    renderCalendar();
    expect(await screen.findByText("Couldn't load the calendar.")).toBeInTheDocument();
  });

  it("keeps the last events and their heading when a reload fails, until one succeeds", async () => {
    const user = userEvent.setup();
    serve([event({ title: "Kept" })]);
    renderCalendar();
    await loaded();
    const status = screen.getByRole("status");
    expect(status).toBeEmptyDOMElement();

    fetchMock.mockRejectedValue(new TypeError("offline"));
    await user.click(screen.getByRole("link", { name: "elsewhere" }));

    expect(
      await screen.findByText("Couldn't refresh the events. These are the last ones loaded."),
    ).toBeInTheDocument();
    expect(screen.getByRole("status")).toBe(status);
    expect(weekTitle()).toBe("31 March to 6 April 2031");
    expect(screen.getByText("Kept")).toBeInTheDocument();

    serve([]);
    await user.click(screen.getByRole("link", { name: "further" }));
    expect(await screen.findByRole("heading", { name: "21 to 27 April 2031" })).toBeInTheDocument();
    expect(status).toHaveTextContent(/^21 to 27 April 2031$/);
    expect(screen.queryByText("Kept")).not.toBeInTheDocument();
  });

  it("ignores a slower answer for a week that was left", async () => {
    const user = userEvent.setup();
    let finishFirst = () => {};
    fetchMock.mockImplementationOnce(
      () =>
        new Promise<Response>((resolve) => {
          finishFirst = () =>
            resolve(answer({ today: "2031-04-01", start: "2031-03-31", events: [] }));
        }),
    );
    renderCalendar("/calendar?date=2031-04-01");
    serve([]);
    await user.click(screen.getByRole("link", { name: "elsewhere" }));
    await loaded();
    const signal = fetchMock.mock.calls[0]![1]!.signal!;
    expect(signal.aborted).toBe(true);

    finishFirst();
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(weekTitle()).toBe("14 to 20 April 2031");
  });

  it("shows a message and a reload link, not a blank app, when the data can't be rendered", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    serve(null);
    renderCalendar("/calendar?date=2031-04-01");

    expect(await screen.findByRole("alert")).toHaveTextContent("This page couldn't be shown.");
    expect(screen.getByRole("link", { name: "Reload the page" })).toHaveAttribute("href");
    // What surrounds the section is still there.
    expect(screen.getByRole("link", { name: "elsewhere" })).toBeInTheDocument();
  });
});

// jsdom doesn't apply stylesheets, so the layout rules are read from the file.
describe("Calendar styles", () => {
  const styles = readFileSync("src/styles.css", "utf8").replaceAll("\r\n", "\n");

  it("has one column, and seven from 1100px", () => {
    const [narrow, wide] = styles.split("@media (min-width: 68.75rem)");
    expect(narrow).toMatch(/\.calendar-week \{[^}]*grid-template-columns: minmax\(0, 1fr\);/);
    expect(wide).toMatch(/\.calendar-week \{[^}]*repeat\(7, minmax\(0, 1fr\)\)/);
  });

  it("cuts a long title to two lines and mutes a free one", () => {
    expect(styles).toMatch(/\.calendar-title \{[^}]*-webkit-line-clamp: 2;/);
    expect(styles).toMatch(/\[data-shows-as="free"\] \.calendar-title \{\s*color: var\(--color-muted\)/);
  });

  it("gives the main action a highlight outline and text", () => {
    const [, rule] = /\.button-main \{([^}]*)\}/.exec(styles) ?? [];
    expect(rule).toMatch(/\bborder-color: var\(--color-highlight\);/);
    expect(rule).toMatch(/(?<!-)\bcolor: var\(--color-highlight\);/);
  });

  it("uses no raw colour outside the tokens", () => {
    const rules = styles.slice(styles.indexOf("*,"));
    expect(rules).not.toMatch(/#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(/);
  });
});
