import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ChatStatus } from "../api/chat";
import App from "../App";
import { stubFetchBesideTimer } from "../test-timer";

const SEND = "{Control>}{Enter}{/Control}";
const BUDGET = {
  month: "2031-06",
  spend_nzd: "0",
  cap_nzd: "30",
  percent_used: 0,
  state: "normal",
  hard_stop: false,
};
const SAVED = { task: "ABC-123", reason: "tiring", parked: "2031-06-03", comes_back: "2031-06-04" };
const SAID =
  "Parked ABC-123 (tiring). It comes back on 4 June 2031, " +
  "for 15 minutes at the start of the first work block.";

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const fetchMock = vi.fn<typeof fetch>();
let ai: ChatStatus["ai"];
/** Answers the oldest unanswered POST. */
let answers: { resolve: (r: Response) => void; reject: (e: unknown) => void }[];

const answer = (response: Response) => act(async () => answers.shift()!.resolve(response));

const posts = () =>
  fetchMock.mock.calls
    .filter(([url, init]) => init?.method === "POST" && url !== "/api/activity/section-opens")
    .map(([url, init]) => [url, JSON.parse(init!.body as string).text]);

beforeEach(() => {
  ai = "ready";
  answers = [];
  fetchMock.mockReset();
  fetchMock.mockImplementation((url, init) => {
    if (url === "/api/activity/section-opens") {
      return Promise.resolve(json({ id: 1 }, 201));
    }
    if (String(url).startsWith("/api/questions")) {
      return Promise.resolve(json({ questions: [], truncated: false }));
    }
    if (url === "/api/chat/status") {
      return Promise.resolve(json({ ai, document: "loaded", budget: BUDGET }));
    }
    if (init?.method !== "POST") {
      return Promise.resolve(json({ conversation_id: null, messages: [], older_before: null }));
    }
    return new Promise<Response>((resolve, reject) => answers.push({ resolve, reject }));
  });
  stubFetchBesideTimer(fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

const box = () => screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Message to MILES" });
const status = () => within(screen.getByRole("main")).getByRole("status");

async function openChat() {
  render(
    <MemoryRouter initialEntries={["/chat"]}>
      <App />
    </MemoryRouter>,
  );
  await waitFor(() => expect(status()).not.toHaveTextContent("Loading"));
  return userEvent.setup();
}

describe("Typing /park", () => {
  it("saves from the keyboard, says what was saved and sends no message", async () => {
    const user = await openChat();
    await user.keyboard(`/park ABC-123 tiring${SEND}`);
    await user.keyboard(SEND); // a second press does nothing
    expect(posts()).toEqual([["/api/chat/park", "/park ABC-123 tiring"]]);

    await answer(json(SAVED));

    expect(status()).toHaveTextContent(SAID);
    expect(box()).toHaveValue("");
    expect(box()).toHaveFocus();
    expect(
      within(screen.getByRole("region", { name: "Conversation" })).queryAllByRole("listitem"),
    ).toEqual([]);
  });

  it.each(["/park", " /PARK x y \n", "/park\nABC-123 tiring"])(
    "never sends %j as a message",
    async (typed) => {
      const user = await openChat();
      await user.click(box());
      await user.paste(typed);
      await user.keyboard(SEND);
      expect(posts()).toEqual([["/api/chat/park", typed]]);
    },
  );

  it.each(["/parking a b", "park a b", "what does /park do?"])(
    "sends %j as a message",
    async (typed) => {
      const user = await openChat();
      await user.keyboard(`${typed}${SEND}`);
      expect(posts()).toEqual([["/api/chat/messages", typed]]);
    },
  );

  it("keeps the text and says why when nothing was saved, then can try again", async () => {
    const user = await openChat();
    await user.keyboard(`/park ABC-123 tiring${SEND}`);
    await answer(json({ detail: "Made-up reason.", code: "park_already_parked" }, 409));

    expect(status()).toHaveTextContent("Made-up reason.");
    expect(box()).toHaveValue("/park ABC-123 tiring");

    await user.keyboard(SEND);
    expect(status()).not.toHaveTextContent("Made-up reason.");
    await answer(json(SAVED));
    expect(status()).toHaveTextContent(SAID);
  });

  it("keeps the text when MILES can't be reached", async () => {
    const user = await openChat();
    await user.keyboard(`/park ABC-123 tiring${SEND}`);
    await act(async () => answers.shift()!.reject(new TypeError("offline")));

    expect(status()).toHaveTextContent("may not be saved. Check journal.md.");
    expect(box()).toHaveValue("/park ABC-123 tiring");
  });

  it("keeps what was typed while it was saving", async () => {
    const user = await openChat();
    await user.keyboard(`/park ABC-123 tiring${SEND}`);
    await user.clear(box());
    await user.keyboard("next thing");
    await answer(json(SAVED));
    expect(box()).toHaveValue("next thing");
  });

  it("works with no Claude key", async () => {
    ai = "no_key";
    const user = await openChat();
    await user.keyboard("/park ABC-123 tiring");
    expect(screen.getByRole("button", { name: "Send" })).toBeEnabled();
    await user.keyboard(SEND);
    expect(posts()).toEqual([["/api/chat/park", "/park ABC-123 tiring"]]);
  });

  it("works while a reply is awaited, and the next message takes the line away", async () => {
    const user = await openChat();
    await user.keyboard(`first${SEND}`);
    await user.keyboard(`/park ABC-123 tiring${SEND}`);
    expect(posts().at(-1)).toEqual(["/api/chat/park", "/park ABC-123 tiring"]);

    await act(async () => answers.pop()!.resolve(json(SAVED)));
    expect(status()).toHaveTextContent(SAID);
    await answer(json({ detail: "Made up.", code: "internal_error" }, 500));

    await user.clear(box());
    await user.keyboard(`second${SEND}`);
    expect(status()).not.toHaveTextContent("Parked ABC-123");
  });
});
