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
/** Each all-day bar's words, grid columns and lane. */
const bars = () =>
  [...document.querySelectorAll<HTMLElement>(".calendar-bar")].map((bar) => [
    bar.textContent,
    bar.style.gridColumn,
    bar.style.gridRow,
  ]);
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
      "Monday 31",
      "Tuesday · today 1",
      "Wednesday 2",
      "Thursday 3",
      "Friday 4",
      "Saturday 5",
      "Sunday 6",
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

  it("keeps all-day events in their own strip, and timed ones in the API's order", async () => {
    serve([
      event({ title: "Night watch", start: "2031-03-31T22:00:00+13:00", end: "2031-04-01T02:00:00+13:00" }),
      allDay("Holiday", "2031-04-01", "2031-04-02"),
      event({ title: "Early", start: "2031-04-01T08:00:00+13:00", end: "2031-04-01T08:30:00+13:00" }),
      event({ title: "Later" }),
    ]);
    renderCalendar();
    await loaded();

    expect(texts(/Tuesday/)).toEqual([
      "until 02:00Night watchwork",
      "08:00Earlywork",
      "09:00Laterwork",
    ]);
    expect(texts(/Monday/)).toEqual(["22:00Night watchwork"]);
    expect(bars()).toEqual([["Holiday", "2 / 3", "1"]]);
    expect(day(/Wednesday/).getByText("No events")).toBeInTheDocument();
    expect(screen.getAllByText("No events")).toHaveLength(5);
  });

  it("draws one bar across the days an all-day event covers, not the exclusive end", async () => {
    serve([allDay("Trip", "2031-04-02", "2031-04-05")]);
    renderCalendar();
    await loaded();

    expect(bars()).toEqual([["Trip", "3 / 6", "1"]]);
    const empty = [/Monday/, /Tuesday/, /Saturday/, /Sunday/];
    for (const name of empty) {
      expect(day(name).getByText("No events")).toBeInTheDocument();
    }
    // A day under the bar doesn't say it has no events.
    for (const name of [/Wednesday/, /Thursday/, /Friday/]) {
      expect(day(name).queryByText("No events")).not.toBeInTheDocument();
    }
  });

  it("puts overlapping bars on their own lines, and clips them to the week", async () => {
    serve([
      allDay("Short", "2031-04-01", "2031-04-02"),
      allDay("Long", "2031-04-01", "2031-04-04"),
      allDay("From last week", "2031-03-20", "2031-04-02"),
      allDay("After", "2031-04-04", "2031-04-20"),
      allDay("Touching", "2031-04-02", "2031-04-03"),
      allDay("Not this week", "2031-04-07", "2031-04-08"),
    ]);
    renderCalendar();
    await loaded();

    expect(bars()).toEqual([
      ["From last week", "1 / 3", "1"],
      ["Long", "2 / 5", "2"],
      ["Short", "2 / 3", "3"],
      ["Touching", "3 / 4", "1"],
      ["After", "5 / 8", "1"],
    ]);
  });

  it("marks a free, tentative or unanswered bar, and names an untitled one", async () => {
    serve([
      { ...allDay("", "2031-03-31", "2031-04-01"), response: "accepted" },
      { ...allDay("Held", "2031-04-01", "2031-04-02"), shows_as: "free" },
      { ...allDay("Maybe", "2031-04-02", "2031-04-03"), response: "tentative" },
      { ...allDay("Invite", "2031-04-03", "2031-04-04"), response: "needs_action" },
    ]);
    renderCalendar();
    await loaded();

    expect(bars().map(([text]) => text)).toEqual([
      "(no title)",
      "Held",
      "Maybetentative",
      "Invitenot answered",
    ]);
    expect(
      [...document.querySelectorAll(".calendar-bar")].map((b) => b.getAttribute("data-shows-as")),
    ).toEqual(["busy", "free", "busy", "busy"]);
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
  const rule = (selector: string) => {
    const at = styles.indexOf(`\n${selector} {`);
    expect(at).toBeGreaterThan(-1);
    return styles.slice(at, styles.indexOf("}", at));
  };

  it("has seven columns at every width", () => {
    expect(rule(".calendar-week")).toContain("grid-template-columns: repeat(7, minmax(0, 1fr));");
    expect(rule(".calendar-all-day")).toContain("repeat(7, minmax(0, 1fr))");
    expect(styles).not.toMatch(/\.calendar-week \{[^}]*grid-template-columns: minmax/);
  });

  it("fills today's header and outlines its box in the highlight colour", () => {
    const header = rule("[data-today] h2 a,\n.card [data-today] > .calendar-day-name");
    expect(header).toContain("background: var(--color-highlight);");
    expect(header).toContain("color: var(--color-bg);");
    expect(rule(".calendar-day[data-today],\n.calendar-day-view[data-today]")).toContain(
      "outline: 1px solid var(--color-highlight);",
    );
  });

  it("wraps a timed title, cuts a bar with an ellipsis and dashes a free event", () => {
    expect(styles).not.toContain("line-clamp");
    expect(rule(".card .calendar-bar p")).toContain("text-overflow: ellipsis;");
    for (const block of [".calendar-block", ".calendar-bar"]) {
      expect(rule(`${block}[data-shows-as="free"]`)).toContain("dashed");
    }
    expect(rule('.card .calendar-block[data-shows-as="free"] .calendar-title')).toContain(
      "color: var(--color-muted);",
    );
  });

  it("keeps the unconnected heading regular and lets the setup guide's path break", () => {
    expect(rule(".calendar-unconnected h2")).toContain("font-weight: 400;");
    expect(rule(".calendar-unconnected")).toContain("overflow-wrap: anywhere;");
  });

  it("leaves the capitals of a calendar's name as written", () => {
    // The first finds the rule shared with the time, the second the marks' own.
    for (const selector of [".calendar-marks", "\n.calendar-marks"]) {
      expect(rule(selector)).not.toContain("text-transform");
    }
    expect(rule("\n.calendar-marks")).toContain("flex-wrap: wrap;");
  });

  it("gives the main action a highlight outline and text", () => {
    const [, main] = /\.button-main \{([^}]*)\}/.exec(styles) ?? [];
    expect(main).toMatch(/\bborder-color: var\(--color-highlight\);/);
    expect(main).toMatch(/(?<!-)\bcolor: var\(--color-highlight\);/);
  });
});
