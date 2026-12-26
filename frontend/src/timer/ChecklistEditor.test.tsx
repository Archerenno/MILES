import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { StrictMode } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import type { PresessionItem } from "../api/presession";

interface Sent {
  method: string;
  url: string;
  body: unknown;
}

/** A stand-in for the routes, with invented items. */
let stored: PresessionItem[];
let writes: Sent[];
/** The next answer for a matching request, instead of the stand-in's own. */
let failures: { method: string; status: number; body?: unknown }[];
/** While set, writes wait here until released. */
let held: (() => void)[] | null;
let nextId: number;
let user: UserEvent;

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

function handle({ method, url, body }: Sent): Response {
  const index = failures.findIndex((failure) => failure.method === method);
  if (index >= 0) {
    const [failure] = failures.splice(index, 1);
    return json(failure!.body ?? { detail: "synthetic", code: "synthetic" }, failure!.status);
  }
  const id = Number(url.split("/")[3]);
  const { text, ids } = (body ?? {}) as { text: string; ids: number[] };
  if (method === "GET") {
    return json({ items: stored });
  }
  if (url === "/api/presession-items/order") {
    if (ids.length !== stored.length || ids.some((each) => !stored.some((i) => i.id === each))) {
      return json({ detail: "changed", code: "presession_items_changed" }, 409);
    }
    stored = ids.map((each) => stored.find((item) => item.id === each)!);
    return json({ items: stored });
  }
  if (method === "POST") {
    const item = { id: nextId++, text };
    stored = [...stored, item];
    return json(item);
  }
  if (method === "PATCH") {
    stored = stored.map((item) => (item.id === id ? { id, text } : item));
    return json({ id, text });
  }
  stored = stored.filter((item) => item.id !== id);
  return json({ deleted: true });
}

const seed = (...texts: string[]) => {
  stored = texts.map((text) => ({ id: nextId++, text }));
};

beforeEach(() => {
  nextId = 1;
  stored = [];
  writes = [];
  failures = [];
  held = null;
  user = userEvent.setup();
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) => {
      if (!url.startsWith("/api/presession-items")) {
        return new Promise<Response>(() => {});
      }
      const sent = {
        method: init?.method ?? "GET",
        url,
        body: init?.body ? (JSON.parse(init.body as string) as unknown) : undefined,
      };
      if (sent.method === "GET") {
        return Promise.resolve(handle(sent));
      }
      writes.push(sent);
      if (held) {
        return new Promise<Response>((resolve) => held!.push(() => resolve(handle(sent))));
      }
      return Promise.resolve(handle(sent));
    }),
  );
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

/** Answers the held writes one at a time, until no more arrive. */
async function release() {
  const waiting = held!;
  while (waiting.length > 0) {
    await act(async () => {
      waiting.shift()!();
      await new Promise((resolve) => setTimeout(resolve));
    });
  }
  held = null;
}

async function open() {
  render(
    <StrictMode>
      <MemoryRouter initialEntries={["/hours"]}>
        <App />
      </MemoryRouter>
    </StrictMode>,
  );
  await screen.findByRole("textbox", { name: "Add an item" });
}

const checklist = () => within(screen.getByRole("region", { name: "Checklist" }));
const addField = () => checklist().getByRole<HTMLInputElement>("textbox", { name: "Add an item" });
const field = (position: number) =>
  checklist().getByRole<HTMLInputElement>("textbox", { name: `Item ${position}` });
const rows = () => checklist().queryAllByRole<HTMLInputElement>("textbox", { name: /^Item \d/ });
const texts = () => rows().map((row) => row.value);
const button = (name: string) => checklist().getByRole("button", { name });
const storedTexts = () => stored.map((item) => item.text);
/** The one line that reads out a move. */
const announced = () =>
  checklist()
    .getAllByRole("status")
    .map((line) => line.textContent)
    .join("");
const altDown = "{Alt>}{ArrowDown}{/Alt}";
const altUp = "{Alt>}{ArrowUp}{/Alt}";

/** Tabs to the element, so the test also proves that the keyboard reaches it. */
async function tabTo(element: HTMLElement) {
  for (let presses = 0; presses < 60; presses++) {
    if (document.activeElement === element) {
      return;
    }
    await user.tab();
  }
  throw new Error("Tab never reached the element");
}

describe("the checklist editor", () => {
  it("shows the items in order", async () => {
    seed("Water", "Desk", "Phone away");
    await open();
    expect(texts()).toEqual(["Water", "Desk", "Phone away"]);
  });

  it("says that the timer starts without a checklist when there are no items", async () => {
    await open();
    expect(checklist().getByText(/starts without a checklist/)).toBeInTheDocument();
    await tabTo(addField());
    await user.keyboard("Water{Enter}");
    await waitFor(() => expect(texts()).toEqual(["Water"]));
    expect(checklist().queryByText(/starts without a checklist/)).not.toBeInTheDocument();
  });

  it("adds one item after another with typing and Enter", async () => {
    await open();
    await tabTo(addField());
    await user.keyboard("  Water {Enter}");
    await waitFor(() => expect(addField()).toHaveValue(""));
    expect(addField()).toHaveFocus();
    await user.keyboard("Desk{Enter}");
    await waitFor(() => expect(texts()).toEqual(["Water", "Desk"]));
    expect(storedTexts()).toEqual(["Water", "Desk"]);
    expect(addField()).toHaveFocus();
  });

  it("goes back to the field after the add button", async () => {
    await open();
    await user.type(addField(), "Water");
    await user.click(button("Add"));
    await waitFor(() => expect(texts()).toEqual(["Water"]));
    expect(addField()).toHaveFocus();
  });

  it("sends one add for a second or held Enter while the first is on its way", async () => {
    await open();
    held = [];
    await tabTo(addField());
    await user.keyboard("Water{Enter}{Enter}");
    fireEvent.keyDown(addField(), { key: "Enter", repeat: true });
    fireEvent.submit(addField().closest("form")!);
    expect(addField()).toHaveAttribute("readonly");
    await release();
    expect(writes).toHaveLength(1);
    expect(texts()).toEqual(["Water"]);
  });

  it("doesn't act on a held Enter", async () => {
    seed("Water");
    await open();
    fireEvent.change(addField(), { target: { value: "Desk" } });
    // False: the browser's own submit is stopped.
    expect(fireEvent.keyDown(addField(), { key: "Enter", repeat: true })).toBe(false);
    fireEvent.change(field(1), { target: { value: "Loft" } });
    fireEvent.keyDown(field(1), { key: "Enter", repeat: true });
    expect(writes).toEqual([]);
  });

  it("saves an edit with Enter and keeps the place", async () => {
    seed("Water", "Desk");
    await open();
    await tabTo(field(1));
    await user.keyboard("{End} bottle ");
    expect(checklist().getByText(/Not saved/)).toBeInTheDocument();
    expect(writes).toEqual([]);
    await user.keyboard("{Enter}");
    await waitFor(() => expect(texts()).toEqual(["Water bottle", "Desk"]));
    expect(writes).toEqual([
      { method: "PATCH", url: "/api/presession-items/1", body: { text: "Water bottle" } },
    ]);
    expect(checklist().queryByText(/Not saved/)).not.toBeInTheDocument();
    expect(field(1)).toHaveFocus();
  });

  it("cancels an edit with Esc", async () => {
    seed("Water");
    await open();
    await tabTo(field(1));
    await user.keyboard("{End}s{Escape}");
    expect(texts()).toEqual(["Water"]);
    expect(field(1)).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(writes).toEqual([]);
  });

  it("sends nothing for Enter on an unchanged item", async () => {
    seed("Water");
    await open();
    await tabTo(field(1));
    await user.keyboard("{Enter}{End} {Enter}");
    expect(writes).toEqual([]);
    expect(texts()).toEqual(["Water"]);
  });

  describe("moving", () => {
    it("moves with Alt Down and Alt Up, keeping focus and announcing once", async () => {
      seed("Water", "Desk", "Phone away");
      await open();
      const moved = field(1);
      await tabTo(moved);

      await user.keyboard(altDown);
      expect(texts()).toEqual(["Desk", "Water", "Phone away"]);
      expect(moved).toHaveFocus();
      expect(announced()).toBe('Moved "Water" to position 2 of 3.');
      expect(screen.getAllByText(/Moved "Water"/)).toHaveLength(1);
      await waitFor(() => expect(storedTexts()).toEqual(["Desk", "Water", "Phone away"]));

      await user.keyboard(altUp);
      expect(texts()).toEqual(["Water", "Desk", "Phone away"]);
      expect(moved).toHaveFocus();
      await waitFor(() => expect(storedTexts()).toEqual(["Water", "Desk", "Phone away"]));
    });

    it("works from a row's button, and by button", async () => {
      seed("Water", "Desk");
      await open();
      await tabTo(button("Remove item 2"));
      const remove = button("Remove item 2");
      await user.keyboard(altUp);
      expect(texts()).toEqual(["Desk", "Water"]);
      expect(remove).toHaveFocus();
      await user.click(button("Move item 1 down"));
      expect(texts()).toEqual(["Water", "Desk"]);
    });

    it("does nothing at either end", async () => {
      seed("Water", "Desk");
      await open();
      await tabTo(field(1));
      await user.keyboard(altUp);
      await tabTo(field(2));
      await user.keyboard(altDown);
      await user.click(button("Move item 1 up"));
      await user.click(button("Move item 2 down"));
      expect(texts()).toEqual(["Water", "Desk"]);
      expect(writes).toEqual([]);
      expect(announced()).toBe("");
      expect(button("Move item 1 up")).toHaveAttribute("aria-disabled", "true");
      expect(button("Move item 2 down")).toHaveAttribute("aria-disabled", "true");
      // Kept from the browser and the field there too.
      expect(fireEvent.keyDown(field(1), { key: "ArrowUp", altKey: true })).toBe(false);
    });

    it.each(["{ArrowDown}", "{Control>}{Alt>}{ArrowDown}{/Alt}{/Control}"])(
      "ignores %s",
      async (keys) => {
        seed("Water", "Desk");
        await open();
        await tabTo(field(1));
        await user.keyboard(keys);
        expect(texts()).toEqual(["Water", "Desk"]);
        expect(writes).toEqual([]);
      },
    );

    it("ends in the order on screen after quick repeated moves", async () => {
      seed("Water", "Desk", "Phone away");
      await open();
      held = [];
      await tabTo(field(1));
      await user.keyboard(altDown + altDown);
      await tabTo(field(1));
      await user.keyboard(altDown);
      expect(texts()).toEqual(["Phone away", "Desk", "Water"]);
      // One request at a time, so a late one can't overtake.
      expect(writes).toHaveLength(1);
      await release();
      expect(storedTexts()).toEqual(["Phone away", "Desk", "Water"]);
      expect(texts()).toEqual(["Phone away", "Desk", "Water"]);
      expect(checklist().getByRole("alert")).toBeEmptyDOMElement();
    });

    it("sends a move made while an add is on its way with the new item", async () => {
      seed("Water", "Desk");
      await open();
      held = [];
      await user.type(addField(), "Loft{Enter}");
      await user.click(button("Move item 1 down"));
      await release();
      expect(storedTexts()).toEqual(["Desk", "Water", "Loft"]);
      expect(texts()).toEqual(["Desk", "Water", "Loft"]);
    });

    it("shows the stored order after a refused move", async () => {
      seed("Water", "Desk");
      await open();
      // Another window added an item, so these ids are no longer all of them.
      stored = [...stored, { id: nextId++, text: "Loft" }];
      await tabTo(field(1));
      await user.keyboard(altDown);
      await waitFor(() => expect(texts()).toEqual(["Water", "Desk", "Loft"]));
      expect(checklist().getByRole("alert")).toHaveTextContent("The stored order is shown.");
      expect(announced()).toBe("");
      await user.click(button("Move item 1 down"));
      expect(checklist().getByRole("alert")).toBeEmptyDOMElement();
    });

    it("goes back to the last stored order when it can't be loaded either", async () => {
      seed("Water", "Desk", "Phone away");
      await open();
      await user.click(button("Move item 1 down"));
      await waitFor(() => expect(storedTexts()).toEqual(["Desk", "Water", "Phone away"]));
      failures = [
        { method: "POST", status: 500 },
        { method: "GET", status: 500 },
      ];
      await user.click(button("Move item 3 up"));
      await waitFor(() =>
        expect(checklist().getByRole("alert")).toHaveTextContent("stored order"),
      );
      expect(texts()).toEqual(["Desk", "Water", "Phone away"]);
    });
  });

  describe("removing", () => {
    it.each([
      { position: 1, left: ["Desk", "Loft"], next: 1 },
      { position: 2, left: ["Water", "Loft"], next: 2 },
      { position: 3, left: ["Water", "Desk"], next: 2 },
    ])("removes item $position and focuses a neighbour", async ({ position, left, next }) => {
      seed("Water", "Desk", "Loft");
      await open();
      await tabTo(button(`Remove item ${position}`));
      await user.keyboard("{Enter}");
      await waitFor(() => expect(texts()).toEqual(left));
      expect(storedTexts()).toEqual(left);
      expect(field(next)).toHaveFocus();
    });

    it("focuses the add field after the only item", async () => {
      seed("Water");
      await open();
      await tabTo(button("Remove item 1"));
      await user.keyboard("{Enter}");
      await waitFor(() => expect(texts()).toEqual([]));
      expect(addField()).toHaveFocus();
    });

    it("leaves focus where the owner has since gone", async () => {
      seed("Water", "Desk");
      await open();
      held = [];
      await user.click(button("Remove item 1"));
      await user.click(addField());
      await release();
      expect(texts()).toEqual(["Desk"]);
      expect(addField()).toHaveFocus();
    });

    it("sends one request for a second press", async () => {
      seed("Water", "Desk");
      await open();
      held = [];
      await user.dblClick(button("Remove item 1"));
      await release();
      expect(writes).toHaveLength(1);
    });

    it("keeps the item and says so when the removal fails", async () => {
      seed("Water");
      await open();
      failures = [{ method: "DELETE", status: 500 }];
      await user.click(button("Remove item 1"));
      expect(await checklist().findByText(/Couldn't remove/)).toBeInTheDocument();
      expect(texts()).toEqual(["Water"]);
    });

    it("drops an item that was already removed elsewhere", async () => {
      seed("Water");
      await open();
      failures = [{ method: "DELETE", status: 404 }];
      await user.click(button("Remove item 1"));
      await waitFor(() => expect(texts()).toEqual([]));
    });
  });

  describe("text that can't be an item", () => {
    const long = "a".repeat(201);

    it.each([
      { typed: "   ", says: "The item is empty." },
      { typed: long, says: "The item is longer than 200 characters." },
    ])("is explained at the add field, and not sent", async ({ typed, says }) => {
      await open();
      await user.type(addField(), `${typed}{Enter}`);
      expect(addField()).toHaveAccessibleDescription(says);
      expect(addField()).toHaveAttribute("aria-invalid", "true");
      expect(addField()).toHaveValue(typed);
      expect(writes).toEqual([]);
      await user.type(addField(), "b");
      expect(addField()).not.toHaveAttribute("aria-invalid");
    });

    it.each([
      { typed: "", says: "The item is empty." },
      { typed: long, says: "The item is longer than 200 characters." },
    ])("is explained at an edited item, and not sent", async ({ typed, says }) => {
      seed("Water");
      await open();
      fireEvent.change(field(1), { target: { value: typed } });
      fireEvent.keyDown(field(1), { key: "Enter" });
      expect(field(1)).toHaveAccessibleDescription(says);
      expect(field(1)).toHaveValue(typed);
      expect(writes).toEqual([]);
    });

    it("allows 200 characters, counted as the server counts them", async () => {
      await open();
      // Two UTF-16 units each, one character each.
      const text = "\u{1F600}".repeat(200);
      fireEvent.change(addField(), { target: { value: ` ${text} ` } });
      fireEvent.submit(addField().closest("form")!);
      await waitFor(() => expect(storedTexts()).toEqual([text]));
    });
  });

  describe("a failed save", () => {
    it("keeps a new item's text, says so, and sends it on the next Enter", async () => {
      await open();
      failures = [{ method: "POST", status: 500 }];
      await user.type(addField(), "Water{Enter}");
      await waitFor(() => expect(addField()).toHaveAccessibleDescription(/Couldn't save/));
      expect(addField()).toHaveValue("Water");
      expect(texts()).toEqual([]);
      await user.keyboard("{Enter}");
      await waitFor(() => expect(texts()).toEqual(["Water"]));
    });

    it("keeps an edit, says so, and Esc still cancels it", async () => {
      seed("Water");
      await open();
      failures = [{ method: "PATCH", status: 500 }];
      await user.type(field(1), "s{Enter}");
      await waitFor(() => expect(field(1)).toHaveAccessibleDescription(/Couldn't save/));
      expect(field(1)).toHaveValue("Waters");
      await user.keyboard("{Escape}");
      expect(field(1)).toHaveValue("Water");
      expect(field(1)).not.toHaveAttribute("aria-invalid");
    });

    it("shows the server's reason for a refused text", async () => {
      await open();
      const errors = [{ loc: ["text"], msg: "The text holds a broken character.", type: "x" }];
      failures = [{ method: "POST", status: 422, body: { detail: "d", code: "c", errors } }];
      await user.type(addField(), "Water{Enter}");
      await waitFor(() =>
        expect(addField()).toHaveAccessibleDescription("The text holds a broken character."),
      );
    });

    it("says a list that didn't load, and loads it on request", async () => {
      seed("Water");
      failures = [
        { method: "GET", status: 500 },
        { method: "GET", status: 500 },
      ];
      render(
        <MemoryRouter initialEntries={["/hours"]}>
          <App />
        </MemoryRouter>,
      );
      expect(await screen.findByText("Couldn't load the checklist.")).toBeInTheDocument();
      expect(checklist().queryByRole("textbox")).not.toBeInTheDocument();
      failures = [];
      await user.click(button("Try again"));
      await waitFor(() => expect(texts()).toEqual(["Water"]));
    });
  });

  describe("staying clear of the command line", () => {
    /** Every element scrolled into view, with what it held at that moment. */
    let scrolled: { element: Element; text: string | null }[];

    beforeEach(() => {
      scrolled = [];
      // jsdom has no scrolling, so there is nothing to spy on.
      Element.prototype.scrollIntoView = function (this: Element) {
        scrolled.push({ element: this, text: this.textContent });
      };
    });

    afterEach(() => {
      delete (Element.prototype as Partial<Element>).scrollIntoView;
    });

    const message = (input: HTMLElement) =>
      document.getElementById(input.getAttribute("aria-describedby")!)!;
    const expectShown = (input: HTMLElement, says: string | RegExp) =>
      waitFor(() => {
        expect(scrolled.at(-1)?.element).toBe(message(input));
        expect(scrolled.at(-1)?.text).toMatch(says);
      });

    it("scrolls the add field back after each add", async () => {
      await open();
      await tabTo(addField());
      await user.keyboard("Water{Enter}");
      await waitFor(() => expect(scrolled.map((each) => each.element)).toEqual([addField()]));
      expect(texts()).toEqual(["Water"]);
      await user.keyboard("Desk{Enter}");
      await waitFor(() =>
        expect(scrolled.map((each) => each.element)).toEqual([addField(), addField()]),
      );
    });

    it("scrolls to the add field's message, each time it is refused", async () => {
      await open();
      await tabTo(addField());
      await user.keyboard("{Enter}");
      await expectShown(addField(), "The item is empty.");
      await user.keyboard("{Enter}");
      expect(scrolled).toHaveLength(2);
    });

    const errors = [{ loc: ["text"], msg: "A broken character.", type: "x" }];
    const refusal = { detail: "d", code: "c", errors };

    it.each([
      { status: 500, body: undefined, says: /Couldn't save/ },
      { status: 422, body: refusal, says: "A broken character." },
    ])("scrolls to the message of a failed add ($status)", async ({ status, body, says }) => {
      seed("Water");
      await open();
      failures = [{ method: "POST", status, body }];
      await tabTo(addField());
      await user.keyboard("Desk{Enter}");
      await expectShown(addField(), says);
    });

    it("scrolls to the message of an emptied item", async () => {
      seed("Water", "Desk");
      await open();
      await tabTo(field(2));
      await user.clear(field(2));
      await user.keyboard("{Enter}");
      await expectShown(field(2), "The item is empty.");
    });

    it.each([
      { status: 500, body: undefined, says: /Couldn't save/ },
      { status: 422, body: refusal, says: "A broken character." },
    ])("scrolls to the message of a failed edit ($status)", async ({ status, body, says }) => {
      seed("Water", "Desk");
      await open();
      failures = [{ method: "PATCH", status, body }];
      await tabTo(field(2));
      await user.keyboard("{End}s{Enter}");
      await expectShown(field(2), says);
    });

    it("scrolls to the line that says an edit isn't saved", async () => {
      seed("Water", "Desk");
      await open();
      await tabTo(field(2));
      await user.keyboard("{End}s");
      const line = checklist().getByText(/^Not saved/);
      expect(scrolled).toEqual([{ element: line, text: line.textContent }]);
      // Back to the stored text: the line is gone, so there is nothing to show.
      await user.keyboard("{Backspace}");
      expect(line).not.toBeInTheDocument();
      expect(scrolled).toHaveLength(1);
    });

    it("scrolls to the message of a failed removal", async () => {
      seed("Water", "Desk");
      await open();
      failures = [{ method: "DELETE", status: 500 }];
      await tabTo(button("Remove item 2"));
      await user.keyboard("{Enter}");
      await expectShown(field(2), /Couldn't remove/);
    });

    it.each([
      { after: "an add", method: "", start: "Loft{Enter}" },
      { after: "a failed add", method: "POST", start: "Loft{Enter}" },
    ])("doesn't scroll after $after once focus has moved", async ({ method, start }) => {
      seed("Water");
      await open();
      held = [];
      failures = method ? [{ method, status: 500 }] : [];
      await tabTo(addField());
      await user.keyboard(start);
      await user.click(field(1));
      await release();
      expect(scrolled).toEqual([]);
    });

    it.each([
      { after: "a failed edit", method: "PATCH" },
      { after: "a failed removal", method: "DELETE" },
    ])("doesn't scroll after $after once focus has moved", async ({ method }) => {
      seed("Water");
      await open();
      held = [];
      failures = [{ method, status: 500 }];
      if (method === "PATCH") {
        await user.type(field(1), "s{Enter}");
      } else {
        await user.click(button("Remove item 1"));
      }
      await user.click(addField());
      // Typing the edit scrolled to its "Not saved" line.
      scrolled = [];
      await release();
      expect(message(field(1))).not.toBeEmptyDOMElement();
      expect(scrolled).toEqual([]);
    });
  });

  it("puts only ids in URLs, and writes nothing to the console", async () => {
    const spies = (["log", "info", "warn", "error", "debug"] as const).map((name) =>
      vi.spyOn(console, name),
    );
    seed("Water", "Desk");
    await open();
    await user.type(addField(), "Loft{Enter}");
    await user.type(field(1), "s{Enter}");
    failures = [{ method: "PATCH", status: 500 }];
    await user.type(field(2), "s{Enter}");
    await user.click(button("Move item 1 down"));
    await user.click(button("Remove item 3"));
    await waitFor(() => expect(writes).toHaveLength(5));
    for (const { url } of writes) {
      expect(url).toMatch(/^\/api\/presession-items(\/\d+|\/order)?$/);
    }
    spies.forEach((spy) => expect(spy).not.toHaveBeenCalled());
  });
});
