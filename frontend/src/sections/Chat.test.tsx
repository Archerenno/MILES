import { readFileSync } from "node:fs";

import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ChatMessage, SendResult } from "../api/chat";
import App from "../App";

const BUDGET: SendResult["budget"] = {
  month: "2031-04",
  spend_nzd: "0.000000",
  cap_nzd: "30",
  percent_used: 0,
  state: "normal",
  hard_stop: false,
};

function owner(id: number, text: string, extra: Partial<ChatMessage> = {}): ChatMessage {
  return {
    id,
    conversation_id: 1,
    role: "owner",
    text,
    created_at: "2031-04-07T09:05:00",
    reply_status: "answered",
    failure_code: null,
    reply_to_id: null,
    advisory: null,
    outcome: null,
    context_headings: null,
    ...extra,
  };
}

function miles(id: number, text: string, headings: string[] = []): ChatMessage {
  return owner(id, text, {
    role: "miles",
    created_at: "2031-04-07T21:30:00",
    reply_status: null,
    reply_to_id: id - 1,
    advisory: true,
    outcome: "ok",
    context_headings: headings,
  });
}

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

const history = (messages: ChatMessage[]) =>
  json({ conversation_id: messages.length ? 1 : null, messages, older_before: null });

const sent = (text: string, id = 1, reply = "A made-up reply.") =>
  json({
    owner_message: owner(id, text),
    reply: miles(id + 1, reply, ["Gears", "Tides"]),
    failure_code: null,
    budget: BUDGET,
  });

const fetchMock = vi.fn<typeof fetch>();

/** The shell posts each section open; chat's own requests are the rest. */
const isSectionOpen = (url: unknown) => url === "/api/activity/section-opens";

const isQuestions = (url: unknown) => String(url).startsWith("/api/questions");

/** Answers chat's requests with `answer`, and section opens and questions apart from them. */
function answerChat(answer: typeof fetch) {
  fetchMock.mockImplementation((url, init) => {
    if (isSectionOpen(url)) {
      return Promise.resolve(json({ id: 1 }, 201));
    }
    if (isQuestions(url)) {
      return Promise.resolve(json({ questions: [], truncated: false }));
    }
    return answer(url, init);
  });
}

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

/** Answers the load with `messages`, and leaves each send for the test to answer. */
function serve(messages: ChatMessage[] = []) {
  const answers: ((response: Response) => void)[] = [];
  const failures: ((reason: unknown) => void)[] = [];
  answerChat((_url, init) => {
    if (init?.method !== "POST") {
      return Promise.resolve(history(messages));
    }
    return new Promise<Response>((resolve, reject) => {
      answers.push(resolve);
      failures.push(reject);
    });
  });
  return {
    answer: (response: Response) => act(async () => answers.shift()?.(response)),
    fail: () => act(async () => failures.shift()?.(new TypeError("offline"))),
  };
}

const posts = () =>
  fetchMock.mock.calls
    .filter(([url, init]) => init?.method === "POST" && !isSectionOpen(url))
    .map(([url, init]) => ({ url, body: JSON.parse(init?.body as string) }));

const box = () => screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Message to MILES" });
// The shell has a status region of its own.
const status = () => within(screen.getByRole("main")).getByRole("status");
const rows = () => within(screen.getByRole("region", { name: "Conversation" })).queryAllByRole("listitem");

async function openChat() {
  render(
    <MemoryRouter initialEntries={["/chat"]}>
      <App />
    </MemoryRouter>,
  );
  await waitFor(() => expect(status()).not.toHaveTextContent("Loading"));
  return userEvent.setup();
}

describe("Chat", () => {
  it("opens from the keyboard with focus in the text box", async () => {
    serve();
    render(
      <MemoryRouter initialEntries={["/nowhere"]}>
        <App />
      </MemoryRouter>,
    );
    const user = userEvent.setup();
    await user.tab();
    await user.tab();
    await user.keyboard("{Enter}");

    expect(screen.getByRole("heading", { level: 1, name: "Chat" })).toBeInTheDocument();
    expect(box()).toHaveFocus();
    expect(fetchMock.mock.calls.map(([url]) => url)).toContain(
      "/api/chat/conversations/current",
    );
  });

  it("shows stored messages with speaker, time, advisory label and headings", async () => {
    serve([owner(1, "What now?"), miles(2, "Polish the brass.", ["Gears", "Rotation"])]);
    await openChat();

    const [question, reply] = rows();
    expect(question).toHaveTextContent("you09:05What now?");
    expect(within(question!).queryByText("advisory")).not.toBeInTheDocument();
    expect(question).not.toHaveTextContent("from:");
    expect(reply).toHaveTextContent("miles");
    expect(reply).toHaveTextContent("21:30");
    expect(within(reply!).getByText("advisory")).toHaveAccessibleDescription(
      "Reasoned from your rules text, not checked by the rules engine.",
    );
    expect(within(reply!).getByText("from: Gears, Rotation")).toBeInTheDocument();
  });

  it("leaves out the headings line when a reply used none", async () => {
    serve([owner(1, "Hello"), miles(2, "Hello.")]);
    await openChat();
    expect(rows()[1]).not.toHaveTextContent("from:");
  });

  it("sends with Enter, showing the message and the waiting line at once", async () => {
    const server = serve();
    const user = await openChat();
    const region = status();
    expect(region).not.toHaveTextContent("thinking");

    await user.keyboard("What gear am I in?{Enter}");

    expect(posts()).toHaveLength(1);
    expect(posts()[0]?.url).toBe("/api/chat/messages");
    expect(posts()[0]?.body.text).toBe("What gear am I in?");
    expect(rows()).toHaveLength(1);
    expect(rows()[0]).toHaveTextContent("What gear am I in?");
    expect(box()).toHaveValue("");
    expect(region).toHaveTextContent("MILES is thinking…");

    await server.answer(sent("What gear am I in?"));

    expect(rows()).toHaveLength(2);
    expect(rows()[1]).toHaveTextContent("A made-up reply.");
    expect(rows()[1]).toHaveTextContent("advisory");
    expect(rows()[1]).toHaveTextContent("from: Gears, Tides");
    expect(status()).toBe(region);
    expect(region).not.toHaveTextContent("thinking");
    expect(region).toHaveTextContent("MILES has replied.");
    expect(box()).toHaveFocus();
  });

  it("adds a line with Shift+Enter and keeps it in the sent and shown text", async () => {
    const server = serve();
    const user = await openChat();

    await user.keyboard("one{Shift>}{Enter}{/Shift}two");
    expect(box()).toHaveValue("one\ntwo");
    expect(posts()).toHaveLength(0);

    await user.keyboard("{Enter}");
    expect(posts()[0]?.body.text).toBe("one\ntwo");
    await server.answer(sent("one\ntwo"));
    expect(rows()[0]?.querySelector(".message-text")?.textContent).toBe("one\ntwo");
  });

  it("does nothing on Enter while the box is empty or blank", async () => {
    serve();
    const user = await openChat();

    await user.keyboard("{Enter}");
    expect(box()).toHaveValue("");
    await user.keyboard("   {Enter}");
    expect(box()).toHaveValue("   ");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(posts()).toHaveLength(0);
  });

  it("sends once however often Enter is pressed while a reply is pending", async () => {
    const server = serve();
    const user = await openChat();

    await user.keyboard("first{Enter}{Enter}");
    await user.keyboard("second{Enter}");
    await user.click(screen.getByRole("button", { name: "Send" }));

    expect(posts()).toHaveLength(1);
    expect(box()).toHaveValue("second");
    await server.answer(sent("first"));
    await user.keyboard("{Enter}");
    expect(posts()).toHaveLength(2);
    expect(posts()[1]?.body.client_token).not.toBe(posts()[0]?.body.client_token);
    expect(posts()[1]?.body.client_token).toBeTruthy();
  });

  it("sends from the button and puts focus back in the text box", async () => {
    serve();
    const user = await openChat();
    await user.keyboard("hello");
    await user.tab();
    expect(screen.getByRole("button", { name: "Send" })).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(posts()).toHaveLength(1);
    expect(box()).toHaveFocus();
  });

  it("counts a stored pending message as a pending reply", async () => {
    serve([owner(1, "Still waiting", { reply_status: "pending" })]);
    const user = await openChat();
    expect(status()).toHaveTextContent("MILES is thinking…");
    await user.keyboard("more{Enter}");
    expect(posts()).toHaveLength(0);
    expect(box()).toHaveValue("more");
  });

  it("holds the message back until the conversation has loaded", async () => {
    let load: (response: Response) => void = () => {};
    answerChat(() => new Promise<Response>((resolve) => (load = resolve)));
    render(
      <MemoryRouter initialEntries={["/chat"]}>
        <App />
      </MemoryRouter>,
    );
    const user = userEvent.setup();
    await user.keyboard("early{Enter}");
    expect(posts()).toHaveLength(0);
    expect(box()).toHaveValue("early");
    await act(async () => load(history([])));
    await user.keyboard("{Enter}");
    expect(posts()).toHaveLength(1);
  });

  it("says when the conversation can't be loaded, and can still send", async () => {
    answerChat((_url, init) =>
      Promise.resolve(init?.method === "POST" ? sent("hello") : json({}, 500)),
    );
    const user = await openChat();
    expect(status()).toHaveTextContent("Couldn't load the conversation.");
    await user.keyboard("hello{Enter}");
    await waitFor(() => expect(rows()).toHaveLength(2));
  });

  it("marks a message MILES couldn't answer", async () => {
    const server = serve();
    const user = await openChat();
    await user.keyboard("hello{Enter}");
    await server.answer(
      json({
        owner_message: owner(1, "hello", {
          reply_status: "failed",
          failure_code: "ai_unreachable",
        }),
        reply: null,
        failure_code: "ai_unreachable",
        budget: BUDGET,
      }),
    );

    expect(rows()).toHaveLength(1);
    expect(rows()[0]).toHaveTextContent("MILES couldn't reply.");
    expect(status()).toHaveTextContent("MILES couldn't reply.");
    expect(status()).not.toHaveTextContent("thinking");
    expect(box()).toHaveValue("");
  });

  it.each([
    ["the request gets no answer", null],
    ["the server refuses", json({ detail: "No key.", code: "no_api_key" }, 409)],
  ])("keeps the text and says so when %s", async (_name, response) => {
    const server = serve();
    const user = await openChat();
    await user.keyboard("keep me{Enter}");
    await (response ? server.answer(response) : server.fail());

    expect(status()).toHaveTextContent("Couldn't send the message.");
    expect(status()).not.toHaveTextContent("thinking");
    expect(rows()).toHaveLength(0);
    expect(box()).toHaveValue("keep me");

    await user.keyboard("{Enter}");
    expect(posts()).toHaveLength(2);
    expect(status()).not.toHaveTextContent("Couldn't send");
  });

  it("puts a failed message ahead of what was typed since", async () => {
    const server = serve();
    const user = await openChat();
    await user.keyboard("first{Enter}");
    await user.keyboard("next");
    await server.fail();
    expect(box()).toHaveValue("first\nnext");
  });

  it("shows HTML and Markdown from the model as literal text", async () => {
    const text = '<img src=x onerror="alert(1)"> **bold** [link](https://example.invalid)';
    serve([owner(1, "Hi"), miles(2, text, ["<b>Gears</b>"])]);
    await openChat();

    const reply = rows()[1]!;
    expect(reply.querySelector(".message-text")?.textContent).toBe(text);
    expect(reply).toHaveTextContent("from: <b>Gears</b>");
    expect(reply.querySelector("img, a, strong, b")).toBeNull();
  });

  it("opens at the newest message and scrolls with Page Up and Page Down", async () => {
    const height = vi.spyOn(Element.prototype, "scrollHeight", "get").mockReturnValue(1000);
    const view = vi.spyOn(Element.prototype, "clientHeight", "get").mockReturnValue(200);
    serve([owner(1, "Hi"), miles(2, "Hello.")]);
    await openChat();
    const log = screen.getByRole("region", { name: "Conversation" });
    expect(log.scrollTop).toBe(1000);

    // Cancelled, so that the text box doesn't move its caret as well.
    expect(fireEvent.keyDown(box(), { key: "PageUp" })).toBe(false);
    expect(log.scrollTop).toBe(820);
    fireEvent.keyDown(box(), { key: "PageUp" });
    expect(log.scrollTop).toBe(640);
    expect(fireEvent.keyDown(box(), { key: "PageDown" })).toBe(false);
    expect(log.scrollTop).toBe(820);
    expect(fireEvent.keyDown(box(), { key: "PageDown", ctrlKey: true })).toBe(true);
    expect(log.scrollTop).toBe(820);
    height.mockRestore();
    view.mockRestore();
  });

  it("follows a new message to the bottom", async () => {
    const height = vi.spyOn(Element.prototype, "scrollHeight", "get").mockReturnValue(1000);
    serve([owner(1, "Hi"), miles(2, "Hello.")]);
    const user = await openChat();
    const log = screen.getByRole("region", { name: "Conversation" });
    log.scrollTop = 0;
    height.mockReturnValue(1100);
    await user.keyboard("more{Enter}");
    expect(log.scrollTop).toBe(1100);
    height.mockRestore();
  });

  it("holds the page at the window's height, so only the conversation scrolls", () => {
    // jsdom loads no stylesheets, so the rules are read from the file.
    const styles = readFileSync("src/styles.css", "utf8").replaceAll("\r\n", "\n");
    expect(styles).toMatch(/\.shell:has\(\.chat\) \{\n  height: 100vh;\n  min-height: 0;/);
    expect(styles).toMatch(/\.shell:has\(\.chat\) \.shell-main,\n\.chat \{\n  min-height: 0;/);
    expect(styles).toMatch(/\.chat-log \{[^}]*min-height: 0;[^}]*overflow-y: auto;/);
    // Without it, each message's visually hidden text stretches the page.
    expect(styles).toMatch(/\.chat-log \{[^}]*position: relative;/);
    expect(styles).toMatch(/\.card p\.message-text \{[^}]*white-space: pre-wrap;/);
  });
});
