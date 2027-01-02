// Parking a task and the flow block, through the whole app by keyboard, against a stand-in for the
// backend (synthetic data only).

import { act, cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import type { ParkingStatus } from "../api/parking";
import type { TimerState } from "../api/timer";
import type { Section } from "../sections/registry";
import { standInForModalDialogs } from "../test-dialogs";
import { duration } from "./format";

const sections: readonly Section[] = [
  { id: "start", label: "Start", path: "/", component: () => <h1>Start</h1> },
];

const json = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status });

let parking: ParkingStatus;
let state: TimerState["state"];
let items: { id: number; text: string }[];
/** Every write, as [path, body]. */
let writes: [string, unknown][];
let reads: number;
/** When set, answers the next park or flow block. */
let nextWrite: (() => Response) | null;

function timer(): TimerState {
  const open = state !== "idle";
  return {
    state,
    as_of: "2031-04-03T02:00:00Z",
    run_id: open ? 1 : null,
    started_at: null,
    pause_kind: null,
    stretch_started_at: null,
    on_task_seconds: open ? 0 : null,
    interval_seconds: open ? 0 : null,
    warn_in_seconds: null,
    flag_in_seconds: null,
    fix_max_minutes: 240,
  };
}

let restoreDialogs: () => void;

beforeEach(() => {
  restoreDialogs = standInForModalDialogs();
  state = "idle";
  items = [];
  writes = [];
  reads = 0;
  nextWrite = null;
  parking = {
    debt_seconds: 2700,
    price_seconds: 900,
    tasks: ["Invented report"],
    waiting: [],
    counting: false,
    flow: null,
    flow_refusal: null,
  };
  vi.stubGlobal("fetch", (async (input, init) => {
    const url = String(input);
    if (init?.method === "POST" && url !== "/api/activity/section-opens") {
      writes.push([url, JSON.parse(String(init.body))]);
      if (nextWrite) {
        const answer = nextWrite();
        nextWrite = null;
        return answer;
      }
      if (url === "/api/parking/parks") {
        parking = { ...parking, debt_seconds: parking.debt_seconds + 900 };
        return json(parking);
      }
      state = "running";
      return json(timer());
    }
    if (url === "/api/timer") {
      return json(timer());
    }
    if (url === "/api/parking") {
      reads += 1;
      return json(parking);
    }
    if (url === "/api/presession-items") {
      return json({ items });
    }
    return new Promise<Response>(() => {});
  }) satisfies typeof fetch);
});

afterEach(() => {
  cleanup();
  restoreDialogs();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

async function open() {
  const user = userEvent.setup();
  render(
    <MemoryRouter>
      <App sections={sections} />
    </MemoryRouter>,
  );
  await screen.findByText("timer idle");
  return user;
}

const alt = (key: string) => `{Alt>}${key}{/Alt}`;
const dialog = () => screen.getByRole("dialog", { name: "Park a task" });
const task = () => within(dialog()).getByLabelText("Task");

describe("parking a task", () => {
  it("is done by keyboard alone, and shows the debt before and after", async () => {
    const user = await open();
    await user.keyboard(alt("p"));
    expect(task()).toHaveFocus();
    expect(
      await within(dialog()).findByText("Debt from parking: 45 min. This park adds 15 min."),
    ).toBeInTheDocument();
    await user.keyboard("Invented filing{Tab}boring{Enter}");
    expect(writes).toEqual([["/api/parking/parks", { name: "Invented filing", reason: "boring" }]]);
    expect(await screen.findByText("Parked. Debt from parking: 1 h.")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("offers earlier tasks, and won't send one again without what changed", async () => {
    const user = await open();
    await user.keyboard(alt("p"));
    await screen.findByText(/This park adds/);
    expect(dialog().querySelector("datalist option")).toHaveAttribute("value", "Invented report");
    await user.keyboard(" invented REPORT {Tab}dull{Enter}");
    expect(writes).toEqual([]);
    expect(within(dialog()).getByRole("alert")).toHaveTextContent("Choose what changed.");
    expect(within(dialog()).getByRole("radio", { name: "1 Split it" })).toHaveFocus();
    await user.keyboard("2{Enter}");
    expect(writes).toEqual([
      ["/api/parking/parks", { name: " invented REPORT ", reason: "dull", change: "next_action" }],
    ]);
  });

  it("drops a task without a word for why", async () => {
    const user = await open();
    await user.keyboard(alt("p"));
    await screen.findByText(/This park adds/);
    await user.keyboard("Invented report");
    await user.click(within(dialog()).getByRole("radio", { name: "5 Dropped it" }));
    expect(within(dialog()).queryByLabelText("Why, in one word")).not.toBeInTheDocument();
    await user.keyboard("{Enter}");
    expect(writes[0]?.[1]).toEqual({ name: "Invented report", reason: "", change: "dropped" });
    expect(await screen.findByText("Dropped. It won't come back.")).toBeInTheDocument();
  });

  it("asks what changed when only the server knows the task", async () => {
    const user = await open();
    await user.keyboard(alt("p"));
    nextWrite = () => json({ code: "park_needs_change", detail: "Say what changed." }, 409);
    await user.keyboard("Invented filing{Tab}boring{Enter}");
    expect(await within(dialog()).findByRole("alert")).toHaveTextContent("Say what changed.");
    expect(within(dialog()).getByRole("radio", { name: "1 Split it" })).toHaveFocus();
    await user.keyboard("1{Enter}");
    expect(writes[1]?.[1]).toMatchObject({ change: "split" });
  });

  it("keeps the dialog open with the reason it was refused", async () => {
    const user = await open();
    await user.keyboard(alt("p"));
    nextWrite = () =>
      json(
        {
          code: "validation_failed",
          detail: "Not valid.",
          errors: [{ loc: ["reason"], msg: "Give one word.", type: "invalid_park" }],
        },
        422,
      );
    await user.keyboard("Invented filing{Tab}two words{Enter}");
    expect(await within(dialog()).findByRole("alert")).toHaveTextContent("Give one word.");
    expect(task()).toHaveValue("Invented filing");
  });
});

describe("the returned tasks", () => {
  beforeEach(() => {
    state = "running";
    parking.waiting = [
      { park_id: 1, name: "Invented report", reason: "dull", remaining_seconds: 900 },
      { park_id: 2, name: "Invented filing", reason: "dull", remaining_seconds: 900 },
    ];
    parking.counting = true;
  });

  async function card() {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    render(
      <MemoryRouter>
        <App sections={sections} />
      </MemoryRouter>,
    );
    await screen.findByText("back today");
  }
  const line = () => screen.getByText("back today").parentElement!.textContent;
  const pass = (seconds: number) => act(() => vi.advanceTimersByTimeAsync(seconds * 1000));

  it("counts down the oldest, lists the rest, and asks again at zero", async () => {
    parking.waiting[0]!.remaining_seconds = 5;
    await card();
    expect(line()).toBe("back today0:05Invented report");
    expect(screen.getByText("then").parentElement).toHaveTextContent("then Invented filing");
    const asked = reads;
    parking = { ...parking, waiting: parking.waiting.slice(1) };
    await pass(6);
    expect(reads).toBe(asked + 1);
    expect(line()).toBe("back today15:00Invented filing");
  });

  it("holds still while the timer isn't counting", async () => {
    parking.counting = false;
    await card();
    await pass(30);
    expect(line()).toBe("back today15:00Invented reportwaiting for the timer");
  });
});

describe("a flow block", () => {
  it("starts an idle timer by keyboard", async () => {
    const user = await open();
    parking.flow = { block_id: 1, remaining_seconds: 7200, counting: true };
    await user.keyboard(alt("b"));
    expect(await screen.findByText("flow block")).toBeInTheDocument();
    expect(writes).toEqual([["/api/parking/flow-blocks", {}]]);
  });

  it("shows the pre-session checklist first when the timer is idle", async () => {
    items = [{ id: 1, text: "Invented step" }];
    const user = await open();
    await user.keyboard(alt("b"));
    await screen.findByRole("dialog", { name: "Before you start" });
    expect(writes).toEqual([]);
    await user.keyboard("{Enter}");
    expect(writes).toEqual([["/api/parking/flow-blocks", {}]]);
  });

  it("says why it is refused, without the checklist", async () => {
    items = [{ id: 1, text: "Invented step" }];
    parking.flow_refusal = "flow_limit_reached";
    const user = await open();
    await user.keyboard(alt("b"));
    expect(await screen.findByText("No flow blocks are left today.")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(writes).toEqual([]);
  });

  it("says why the server refused it", async () => {
    const user = await open();
    nextWrite = () => json({ code: "flow_limit_reached", detail: "None left." }, 409);
    await user.keyboard(alt("b"));
    expect(await screen.findByText("No flow blocks are left today.")).toBeInTheDocument();
  });

  it("says when it is over, until closed", async () => {
    state = "running";
    parking.flow = { block_id: 1, remaining_seconds: 0, counting: false };
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <App sections={sections} />
      </MemoryRouter>,
    );
    expect(
      await screen.findByText("Flow block over. The timer keeps running."),
    ).toBeInTheDocument();
    screen.getByRole("button", { name: "Close" }).focus();
    await user.keyboard("{Enter}");
    expect(screen.queryByText(/Flow block over/)).not.toBeInTheDocument();
  });
});

describe("duration", () => {
  it("words whole minutes", () => {
    expect([0, 900, 3600, 4500].map(duration)).toEqual(["0 min", "15 min", "1 h", "1 h 15 min"]);
  });
});
