import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { StrictMode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Hours as HoursAnswer } from "../api/hours";
import Hours from "./Hours";
import { RELOAD_MS } from "./useReloaded";

// Invented days. Tests run with TZ=Pacific/Auckland, where 00:30 is still the day before in UTC.

// The checklist card shares the page, with requests and an alert region of its own.
vi.mock("./ChecklistEditor", () => ({ ChecklistEditor: () => null }));

const hours: HoursAnswer = {
  day: "2031-03-14",
  week_start: "2031-03-10",
  today_seconds: 0,
  week_seconds: 0,
  working_days: 5,
  average_seconds: 3600,
  off_task_today_seconds: 0,
  flagged: false,
};

interface Write {
  url: string;
  start: string;
  end: string;
}

/** The server's marked days. */
let marked: Set<string>;
let writes: Write[];
let lists: string[];
let failWrite: (write: Write) => boolean;
let failList: boolean;
let holdWrites: Promise<void> | null;

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const refused = () => json({ detail: "synthetic", code: "synthetic" }, 500);
/** The UTC arithmetic here is the test's own, on numbers only. */
const next = (day: string, count = 1) => {
  const [y, m, d] = day.split("-").map(Number);
  return new Date(Date.UTC(y!, m! - 1, d! + count)).toISOString().slice(0, 10);
};
const span = (start: string, end: string) => {
  const days = [];
  for (let day = start; day <= end; day = next(day)) {
    days.push(day);
  }
  return days;
};
const answer = () => json({ days: [...marked].sort() });

beforeEach(() => {
  marked = new Set();
  writes = [];
  lists = [];
  failWrite = () => false;
  failList = false;
  holdWrites = null;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/hours") {
        const off = marked.has("2031-03-14") ? 7200 : 3600;
        return json({ ...hours, average_seconds: off });
      }
      if (init?.method !== "POST") {
        lists.push(url);
        return failList ? refused() : answer();
      }
      const write = { url, ...(JSON.parse(String(init.body)) as { start: string; end: string }) };
      writes.push(write);
      await holdWrites;
      if (failWrite(write)) {
        return refused();
      }
      for (const day of span(write.start, write.end)) {
        if (url === "/api/days-off") {
          marked.add(day);
        } else {
          marked.delete(day);
        }
      }
      return answer();
    }),
  );
  vi.useFakeTimers();
  // Local time: Friday 14 March 2031.
  vi.setSystemTime(new Date(2031, 2, 14, 0, 30));
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const pass = (ms = 0) => act(() => vi.advanceTimersByTimeAsync(ms));

async function open() {
  render(
    <StrictMode>
      <Hours />
    </StrictMode>,
  );
  await pass();
}

const startField = () => screen.getByLabelText<HTMLInputElement>("Start day");
const endField = () => screen.getByLabelText<HTMLInputElement>("End day");
const type = (field: HTMLInputElement, value: string) =>
  fireEvent.change(field, { target: { value } });
const press = async (name: string) => {
  fireEvent.click(screen.getByRole("button", { name }));
  await pass();
};
const rows = () =>
  within(screen.getByRole("list", { name: "Marked days off" }))
    .queryAllByRole("listitem")
    .map((row) => row.querySelector("span")!.textContent);
const remove = (day: string) =>
  screen.getByRole("button", { name: new RegExp(`^Remove \\S+ ${day} `) });
const average = () =>
  within(screen.getByRole("region", { name: "Average per working day" }));

describe("the days off fields", () => {
  it("start at the local today, and mark it through the form's default button", async () => {
    await open();
    expect(startField().value).toBe("2031-03-14");
    expect(endField().value).toBe("2031-03-14");
    expect(lists[0]).toBe("/api/days-off?start=2031-03-14");
    // Enter in a field presses the first submit button.
    const first = startField().form!.querySelector<HTMLButtonElement>("[type=submit]")!;
    expect(first).toHaveTextContent("Mark");
    fireEvent.click(first);
    await pass();
    expect(writes).toEqual([{ url: "/api/days-off", start: "2031-03-14", end: "2031-03-14" }]);
    expect(rows()).toEqual(["Friday 14 March 2031"]);
  });

  it("keep the end on the start until the end is chosen", async () => {
    await open();
    type(startField(), "2031-03-20");
    expect(endField().value).toBe("2031-03-20");
    type(endField(), "2031-03-22");
    type(startField(), "2031-03-21");
    expect(endField().value).toBe("2031-03-22");
    type(endField(), "");
    type(startField(), "2031-03-24");
    expect(endField().value).toBe("2031-03-24");
  });

  it("take an emptied end as the start", async () => {
    await open();
    type(endField(), "");
    await press("Mark");
    expect(writes).toEqual([{ url: "/api/days-off", start: "2031-03-14", end: "2031-03-14" }]);
  });

  it("keep their values after a mark, and then bring the end along again", async () => {
    await open();
    type(endField(), "2031-03-16");
    await press("Mark");
    fireEvent.focus(startField());
    expect([startField().value, endField().value]).toEqual(["2031-03-14", "2031-03-16"]);
    type(startField(), "2031-03-09");
    expect(endField().value).toBe("2031-03-09");
  });

  it.each([
    ["2031-03-20", "2031-03-19", "The end day is before the start day."],
    ["2031-03-20", "2031-05-21", "A range can be at most 62 days."],
    ["1899-12-31", "1900-01-01", "The start day must be from 1900 to 3000."],
    ["3000-01-01", "3000-01-02", "The end day must be from 1900 to 3000."],
    ["", "2031-03-20", "Enter a full start day."],
  ])("explain %s to %s at the field, and send nothing", async (start, end, text) => {
    await open();
    type(startField(), start);
    type(endField(), end);
    for (const name of ["Mark", "Unmark"]) {
      await press(name);
      expect(screen.getByRole("alert")).toHaveTextContent(text);
    }
    const field = text.includes("start day must") || text.includes("full start")
      ? startField()
      : endField();
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(field).toHaveAccessibleDescription(text);
    expect(writes).toEqual([]);
    type(endField(), "2031-03-25");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("send nothing for a half-typed end", async () => {
    await open();
    Object.defineProperty(endField(), "validity", { value: { badInput: true } });
    type(endField(), "");
    await press("Mark");
    expect(screen.getByRole("alert")).toHaveTextContent("Enter a full end day.");
    expect(writes).toEqual([]);
  });

  it("allow exactly 62 days, across a clock change", async () => {
    await open();
    type(startField(), "2031-03-20");
    type(endField(), "2031-05-20");
    await press("Mark");
    expect(writes).toHaveLength(1);
    expect(marked.size).toBe(62);
    expect(rows()).toEqual(["Thursday 20 March 2031 to Tuesday 20 May 2031"]);
  });

  it("move to the new today when the page is left open past midnight", async () => {
    vi.setSystemTime(new Date(2031, 2, 14, 23, 59));
    await open();
    vi.setSystemTime(new Date(2031, 2, 15, 0, 1));
    await press("Mark");
    expect(writes[0]).toMatchObject({ start: "2031-03-15", end: "2031-03-15" });
    expect(startField().value).toBe("2031-03-15");
  });

  it("show the new today as soon as they get focus", async () => {
    await open();
    vi.setSystemTime(new Date(2031, 2, 15, 0, 1));
    fireEvent.focus(startField());
    expect([startField().value, endField().value]).toEqual(["2031-03-15", "2031-03-15"]);
  });

  it("leave a chosen start alone past midnight", async () => {
    await open();
    type(startField(), "2031-03-20");
    vi.setSystemTime(new Date(2031, 2, 15, 0, 1));
    await press("Mark");
    expect(writes[0]).toMatchObject({ start: "2031-03-20", end: "2031-03-20" });
  });

  it("undo a past mark with unmark", async () => {
    await open();
    type(startField(), "2031-03-11");
    await press("Mark");
    expect(marked.has("2031-03-11")).toBe(true);
    expect(rows()).toEqual([]);
    expect(screen.getByText("Marked Tuesday 11 March 2031.")).toBeInTheDocument();
    await press("Unmark");
    expect(writes[1]).toEqual({
      url: "/api/days-off/remove",
      start: "2031-03-11",
      end: "2031-03-11",
    });
    expect(marked.size).toBe(0);
    expect(screen.getByText("Unmarked Tuesday 11 March 2031.")).toBeInTheDocument();
  });

  it("send once while a write is on its way", async () => {
    let release = () => {};
    holdWrites = new Promise((resolve) => (release = resolve));
    await open();
    await press("Mark");
    await press("Mark");
    release();
    await pass();
    expect(writes).toHaveLength(1);
  });

  it("ignore a held Enter", async () => {
    await open();
    const button = screen.getByRole("button", { name: "Mark" });
    expect(fireEvent.keyDown(button, { key: "Enter", repeat: true })).toBe(false);
    expect(fireEvent.keyDown(button, { key: "Enter" })).toBe(true);
  });

  it("ignore a held Enter on remove, which is outside the form", async () => {
    marked = new Set(["2031-03-14"]);
    await open();
    const button = remove("14");
    expect(fireEvent.keyDown(button, { key: "Enter", repeat: true })).toBe(false);
    expect(fireEvent.keyDown(button, { key: "Enter" })).toBe(true);
  });
});

describe("the marked days", () => {
  it("are listed from today on, with days in a row joined", async () => {
    marked = new Set(["2031-03-13", "2031-03-14", "2031-03-15", "2031-03-17", "2033-01-01"]);
    await open();
    expect(rows()).toEqual([
      "Friday 14 March 2031 to Saturday 15 March 2031",
      "Monday 17 March 2031",
      "Saturday 1 January 2033",
    ]);
  });

  it("drop yesterday once it is past", async () => {
    vi.setSystemTime(new Date(2031, 2, 14, 23, 59, 30));
    marked = new Set(["2031-03-14", "2031-03-15"]);
    await open();
    await pass(RELOAD_MS);
    expect(rows()).toEqual(["Saturday 15 March 2031"]);
    expect(lists.at(-1)).toBe("/api/days-off?start=2031-03-15");
  });

  it("say when there are none", async () => {
    await open();
    expect(screen.getByText("No days off from today.")).toBeInTheDocument();
  });

  it("lose a removed range, and focus moves to the one in its place, then before it", async () => {
    marked = new Set(["2031-03-17", "2031-03-19", "2031-03-21"]);
    await open();
    remove("17").focus();
    fireEvent.click(remove("17"));
    await pass();
    expect(rows()).toHaveLength(2);
    expect(remove("19")).toHaveFocus();

    remove("21").focus();
    fireEvent.click(remove("21"));
    await pass();
    expect(remove("19")).toHaveFocus();

    fireEvent.click(remove("19"));
    await pass();
    expect(startField()).toHaveFocus();
    expect(screen.getByText("Removed Wednesday 19 March 2031.")).toBeInTheDocument();
  });

  it("ignore a held Enter in the start field, where focus goes after the last one", async () => {
    marked = new Set(["2031-03-14"]);
    await open();
    remove("14").focus();
    fireEvent.click(remove("14"));
    await pass();

    expect(startField()).toHaveFocus();
    expect(fireEvent.keyDown(startField(), { key: "Enter", repeat: true })).toBe(false);
    expect(fireEvent.keyDown(startField(), { key: "Enter" })).toBe(true);
  });

  it("keep focus right when a load arrives while a range is being removed", async () => {
    marked = new Set(["2031-03-17", "2031-03-19"]);
    let release = () => {};
    holdWrites = new Promise((resolve) => (release = resolve));
    await open();
    remove("17").focus();
    fireEvent.click(remove("17"));
    fireEvent(window, new Event("focus"));
    await pass();
    release();
    await pass();
    expect(remove("19")).toHaveFocus();
  });

  it("don't take focus back from where the owner has gone", async () => {
    marked = new Set(["2031-03-17", "2031-03-19"]);
    let release = () => {};
    holdWrites = new Promise((resolve) => (release = resolve));
    await open();
    remove("17").focus();
    fireEvent.click(remove("17"));
    endField().focus();
    release();
    await pass();
    expect(endField()).toHaveFocus();
  });

  it("are removed in steps of 62 days when a joined range is longer", async () => {
    marked = new Set(span("2031-03-14", next("2031-03-14", 129)));
    await open();
    fireEvent.click(screen.getByRole("button", { name: /^Remove / }));
    await pass();
    expect(writes.map((w) => span(w.start, w.end).length)).toEqual([62, 62, 6]);
    expect(marked.size).toBe(0);
    expect(rows()).toEqual([]);
  });

  it("show what is left, and keep focus in the list, when a later step fails", async () => {
    marked = new Set(span("2031-03-14", next("2031-03-14", 99)));
    failWrite = () => writes.length === 2;
    await open();
    const button = screen.getByRole("button", { name: /^Remove / });
    button.focus();
    fireEvent.click(button);
    await pass();
    expect(screen.getByText("Couldn't remove those days. Try again.")).toBeInTheDocument();
    expect(rows()).toEqual(["Thursday 15 May 2031 to Saturday 21 June 2031"]);
    expect(screen.getByRole("button", { name: /^Remove / })).toHaveFocus();
  });
});

describe("the average and failures", () => {
  it("updates the average after a mark and after a removal", async () => {
    await open();
    expect(average().getByText("1h 00m")).toBeInTheDocument();
    await press("Mark");
    expect(average().getByText("2h 00m")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^Remove / }));
    await pass();
    expect(average().getByText("1h 00m")).toBeInTheDocument();
  });

  it("keeps what was entered when a mark fails, and says so quietly", async () => {
    failWrite = () => true;
    await open();
    type(startField(), "2031-03-20");
    type(endField(), "2031-03-22");
    await press("Mark");
    expect(screen.getByText("Couldn't mark those days. Try again.")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect([startField().value, endField().value]).toEqual(["2031-03-20", "2031-03-22"]);

    failWrite = () => false;
    await press("Mark");
    expect(screen.queryByText(/Couldn't mark/)).not.toBeInTheDocument();
    expect(marked.size).toBe(3);
  });

  it("says when the list can't load, and recovers", async () => {
    failList = true;
    await open();
    expect(screen.getByText("Couldn't load days off.")).toBeInTheDocument();
    expect(screen.queryByText("No days off from today.")).not.toBeInTheDocument();
    failList = false;
    await pass(RELOAD_MS);
    expect(screen.queryByText("Couldn't load days off.")).not.toBeInTheDocument();
    expect(screen.getByText("No days off from today.")).toBeInTheDocument();
  });

  it("keeps the list, and says so, when a reload fails", async () => {
    marked = new Set(["2031-03-17"]);
    await open();
    failList = true;
    await pass(RELOAD_MS);
    expect(screen.getByText("Couldn't refresh the days off.")).toBeInTheDocument();
    expect(rows()).toEqual(["Monday 17 March 2031"]);
  });
});
