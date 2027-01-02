import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { StrictMode } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import type { Block } from "../api/blocks";
import type { Hours } from "../api/hours";
import { standInForModalDialogs } from "../test-dialogs";

// Synthetic data only.
const hours: Hours = {
  day: "2030-01-09",
  week_start: "2030-01-07",
  today_seconds: 3600,
  week_seconds: 7200,
  working_days: 2,
  average_seconds: 1800,
  off_task_today_seconds: 0,
  flagged: false,
};

const block = (id: number, change: Partial<Block> = {}): Block => ({
  id,
  start_day: "2030-01-09",
  start_time: "09:00",
  end_day: "2030-01-09",
  end_time: "10:30",
  on_task_seconds: 4800,
  off_task_seconds: 630,
  by_hand: false,
  ...change,
});

let writes: { url: string; body: unknown }[];
let blocks: () => Promise<Response>;
let write: () => Promise<Response>;
let asked: number;
let restoreDialogs: () => void;

const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }));

const refuse = (msg: string) =>
  json(
    {
      detail: "The request isn't valid.",
      code: "validation_failed",
      errors: [{ loc: [], msg, type: "invalid_block" }],
    },
    422,
  );

beforeEach(() => {
  restoreDialogs = standInForModalDialogs();
  writes = [];
  asked = 0;
  blocks = () =>
    json({
      blocks: [
        block(2),
        block(1, {
          start_day: "2030-01-07",
          start_time: "23:00",
          end_day: "2030-01-08",
          end_time: "00:30",
          off_task_seconds: 0,
          by_hand: true,
        }),
      ],
    });
  write = () => json({ id: 7 }, 201);
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date(2030, 0, 9, 12, 0));
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) => {
      if (url === "/api/hours") {
        asked += 1;
        return json(hours);
      }
      if (!url.startsWith("/api/hours/blocks")) {
        return new Promise<Response>(() => {});
      }
      if (init?.method !== "POST") {
        return blocks();
      }
      writes.push({ url, body: JSON.parse(String(init.body)) });
      return write();
    }),
  );
});

afterEach(() => {
  vi.useRealTimers();
  cleanup();
  restoreDialogs();
  vi.unstubAllGlobals();
});

const settle = () => act(async () => {});

async function open(path = "/hours") {
  render(
    <StrictMode>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </StrictMode>,
  );
  await settle();
}

async function press(key: string, options: object = {}) {
  fireEvent.keyDown(document.activeElement ?? document.body, { key, ...options });
  await settle();
}

const addWork = () => press("a", { altKey: true });
const dialog = (name = "Add work") => screen.getByRole("dialog", { name });
const field = (label: string) =>
  within(screen.getByRole("dialog")).getByLabelText(label) as HTMLInputElement;
const type = (label: string, value: string) =>
  fireEvent.change(field(label), { target: { value } });
// `Enter` in a field submits the form, which jsdom does only for a click on its submit button.
async function save() {
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  await settle();
}

describe("adding work", () => {
  it("opens with Alt A on the minutes, and one number is enough", async () => {
    await open();
    await addWork();
    expect(field("Minutes worked")).toHaveFocus();
    expect(field("Minutes worked").form).toContainElement(
      screen.getByRole("button", { name: "Save" }),
    );
    expect(screen.getByRole("button", { name: "Save" })).toHaveAttribute("type", "submit");
    const first = asked;

    type("Minutes worked", "90");
    await save();

    expect(writes).toEqual([{ url: "/api/hours/blocks", body: { minutes: 90 } }]);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByText("Work added")).toBeInTheDocument();
    expect(asked).toBe(first + 1);
  });

  it("sends off-task minutes and an earlier end", async () => {
    await open();
    await addWork();
    type("Minutes worked", "90");
    type("Off-task minutes (optional)", "20");
    type("End day", "2030-01-08");
    type("End time", "17:15");
    await save();

    expect(writes[0]!.body).toEqual({
      minutes: 90,
      off_task_minutes: 20,
      day: "2030-01-08",
      time: "17:15",
    });
  });

  it("means now when left open past midnight with no end time", async () => {
    await open();
    await addWork();
    vi.setSystemTime(new Date(2030, 0, 10, 0, 1));
    type("Minutes worked", "30");
    await save();

    expect(writes[0]!.body).toEqual({ minutes: 30 });
  });

  it.each(["", "0", "-5", "1.5"])("asks for whole minutes, not %j", async (minutes) => {
    await open();
    await addWork();
    type("Minutes worked", minutes);
    await save();

    expect(screen.getByRole("alert")).toHaveTextContent("Enter the minutes worked");
    expect(writes).toEqual([]);
  });

  it("doesn't take a half-typed end time for now", async () => {
    await open();
    await addWork();
    type("Minutes worked", "30");
    Object.defineProperty(field("End time"), "validity", { value: { badInput: true } });
    await save();

    expect(screen.getByRole("alert")).toHaveTextContent("half typed");
    expect(writes).toEqual([]);
  });

  it("shows why it was refused, keeps what was typed and can send again", async () => {
    write = () => refuse("The block overlaps another block.");
    await open();
    await addWork();
    type("Minutes worked", "90");
    type("End time", "10:00");
    const first = asked;
    await save();

    expect(screen.getByRole("alert")).toHaveTextContent(
      "The block wasn't saved. The block overlaps another block.",
    );
    expect(field("Minutes worked").value).toBe("90");
    expect(field("End time").value).toBe("10:00");
    expect(asked).toBe(first);

    write = () => json({ id: 7 }, 201);
    await save();
    expect(writes).toHaveLength(2);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("sends once however often it is saved while waiting", async () => {
    write = () => new Promise(() => {});
    await open();
    await addWork();
    type("Minutes worked", "90");
    await save();
    await save();

    expect(writes).toHaveLength(1);
  });

  it("says so when a write fails after the dialog was closed", async () => {
    let fail: () => void = () => {};
    write = () => new Promise((_, reject) => (fail = () => reject(new Error("synthetic"))));
    await open();
    await addWork();
    type("Minutes worked", "90");
    await save();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await act(async () => fail());

    expect(screen.getByText("The block wasn't saved")).toBeInTheDocument();
  });

  it("opens from the palette on any screen, and from the button on Hours", async () => {
    await open("/chat");
    await press("k", { ctrlKey: true });
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "add work" } });
    await press("Enter");
    expect(dialog()).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    fireEvent.click(screen.getByRole("link", { name: "Hours" }));
    await settle();
    fireEvent.click(screen.getByRole("button", { name: /^Add work/ }));
    expect(dialog()).toBeInTheDocument();
  });

  it("doesn't open over another dialog", async () => {
    await open();
    await press("l");
    await addWork();
    act(() => void window.dispatchEvent(new Event("miles:open-add-work")));

    expect(screen.getAllByRole("dialog")).toHaveLength(1);
  });
});

async function correct() {
  await open();
  fireEvent.click(screen.getByRole("button", { name: "Correct a block" }));
  await settle();
}

describe("correcting a block", () => {
  it("lists the recent blocks with the latest chosen and focused", async () => {
    await correct();

    const picker = within(dialog("Correct a block")).getByRole("combobox", { name: "Block" });
    expect(picker).toHaveFocus();
    expect(
      within(picker)
        .getAllByRole("option")
        .map((option) => option.textContent),
    ).toEqual([
      "Wed 9 Jan 09:00 to 10:30 · 1h 20m on task",
      "Mon 7 Jan 23:00 to Tue 8 Jan 00:30 · 1h 20m on task · by hand",
    ]);
    expect(field("End time").value).toBe("10:30");
    expect(field("Off-task minutes").value).toBe("10");
  });

  it("sends only what changed", async () => {
    write = () => json({ id: 2 });
    await correct();
    type("End time", "10:00");
    await save();

    expect(writes).toEqual([
      { url: "/api/hours/blocks/2", body: { end: { day: "2030-01-09", time: "10:00" } } },
    ]);
    expect(screen.getByText("Block corrected")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("shows another block's values when it is picked", async () => {
    await correct();
    fireEvent.change(screen.getByRole("combobox", { name: "Block" }), { target: { value: "1" } });
    expect(field("Start time").value).toBe("23:00");
    type("Start day", "2030-01-06");
    type("Off-task minutes", "15");
    await save();

    expect(writes[0]).toEqual({
      url: "/api/hours/blocks/1",
      body: { start: { day: "2030-01-06", time: "23:00" }, off_task_minutes: 15 },
    });
  });

  it("sends a cleared off-task field as a mistake, and 0 as none", async () => {
    await correct();
    type("Off-task minutes", "-1");
    await save();
    expect(screen.getByRole("alert")).toHaveTextContent("off-task minutes");
    type("Off-task minutes", "0");
    await save();

    expect(writes.map(({ body }) => body)).toEqual([{ off_task_minutes: 0 }]);
  });

  it("asks for both halves of a time", async () => {
    await correct();
    type("Start time", "");
    await save();

    expect(screen.getByRole("alert")).toHaveTextContent("day and the time of the start");
    expect(writes).toEqual([]);
  });

  it("shows a refusal and keeps what was typed", async () => {
    write = () => refuse("The off-task time is longer than the block has room for.");
    await correct();
    type("Off-task minutes", "500");
    await save();

    expect(screen.getByRole("alert")).toHaveTextContent("longer than the block");
    expect(field("Off-task minutes").value).toBe("500");
  });

  it("says when there is nothing to correct", async () => {
    blocks = () => json({ blocks: [] });
    await correct();
    expect(screen.getByText("No finished blocks yet.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save" })).not.toBeInTheDocument();
  });

  it("says when the blocks can't be loaded", async () => {
    blocks = () => json({}, 500);
    await correct();
    expect(screen.getByText("Couldn't load the blocks.")).toBeInTheDocument();
  });
});
