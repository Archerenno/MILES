import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ChatMessage } from "../api/chat";
import type { Question } from "../api/questions";
import App from "../App";
import { standInForModalDialogs } from "../test-dialogs";
import { stubFetchBesideTimer } from "../test-timer";
import { REREAD_MS } from "./useQuestions";

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

const CHOICES = [
  { number: 1, value: "2", label: "2 blocks" },
  { number: 2, value: "4", label: "4 blocks" },
  { number: 3, value: "6", label: "6 blocks" },
  // The server adds this one to every choice question.
  { number: 4, value: "Other", label: "Other" },
];

function question(id: number, extra: Partial<Question> = {}): Question {
  return {
    id,
    source: "made_up",
    prompt: `Invented question ${id}?`,
    kind: "choice",
    choices: CHOICES,
    default_value: null,
    expires_at: null,
    status: "pending",
    answer_value: null,
    answer_text: null,
    answered_by: null,
    resolved_at: null,
    created_at: `2031-04-07T10:0${id}:00Z`,
    matched_choice: null,
    ...extra,
  };
}

const free = (id: number, extra: Partial<Question> = {}) =>
  question(id, { kind: "free_text", choices: null, ...extra });

const answered = (q: Question, number = 2, by: "owner" | "default" = "owner"): Question => ({
  ...q,
  status: by === "owner" ? "answered" : "timed_out",
  answer_value: CHOICES[number - 1]!.value,
  matched_choice: CHOICES[number - 1]!,
  answered_by: by,
});

function message(id: number, created_at: string, text: string): ChatMessage {
  return {
    id,
    conversation_id: 1,
    role: "owner",
    text,
    created_at,
    reply_status: "answered",
    failure_code: null,
    reply_to_id: null,
    advisory: null,
    outcome: null,
    context_headings: null,
    recalled_dates: null,
    skipped_files: null,
  };
}

/** A made-up backend: `questions` is what it holds, and each test changes it. */
let questions: Question[];
let messages: ChatMessage[];
let onAnswer: (q: Question, text: string, other?: boolean) => Response | Promise<Response>;
let listFails: boolean;
let ai: "ready" | "no_key";

const fetchMock = vi.fn<typeof fetch>();

const json409 = (code: string) => json({ detail: "Made up.", code }, 409);

function backend(url: string, init?: RequestInit): Response | Promise<Response> {
  if (url === "/api/activity/section-opens") {
    return json({ id: 1 }, 201);
  }
  if (url === "/api/chat/status") {
    return json({
      ai,
      document: "loaded",
      budget: {
        month: "2031-04",
        spend_nzd: "0.000000",
        cap_nzd: "30",
        percent_used: 0,
        state: "normal",
        hard_stop: false,
      },
    });
  }
  if (url === "/api/chat/conversations/current") {
    return json({ conversation_id: messages.length ? 1 : null, messages, older_before: null });
  }
  if (url === "/api/chat/conversations") {
    messages = [];
    return json({ cleared: true });
  }
  if (url === "/api/chat/messages") {
    return json({ detail: "No Claude API key is set.", code: "no_api_key" }, 409);
  }
  if (url.startsWith("/api/questions?")) {
    if (listFails) {
      return json({ detail: "The database is busy.", code: "database_busy" }, 503);
    }
    const since = new URL(url, "http://x").searchParams.get("since");
    const listed = questions.filter((q) =>
      since ? Date.parse(q.created_at) >= Date.parse(since) : q.status === "pending",
    );
    return json({ questions: listed, truncated: false });
  }
  const id = Number(url.split("/")[3]);
  const found = questions.find((q) => q.id === id);
  if (!found) {
    return json({ detail: "No question has this id.", code: "not_found" }, 404);
  }
  if (init?.method === "POST") {
    const body = JSON.parse(init.body as string) as { text: string; other?: boolean };
    return onAnswer(found, body.text, body.other);
  }
  return json(found);
}

/** Stores what was sent, as the server would: a position, or the owner's words. */
const accept = (q: Question, text: string, other?: boolean): Response => {
  const number = !other && q.choices ? Number(text) : 0;
  const done: Question = number
    ? answered(q, number)
    : { ...q, status: "answered", answer_value: text.trim(), answered_by: "owner" };
  questions = questions.map((old) => (old.id === q.id ? done : old));
  return json(done);
};

let visibility: DocumentVisibilityState;

beforeEach(() => {
  questions = [];
  messages = [];
  onAnswer = accept;
  listFails = false;
  ai = "ready";
  visibility = "visible";
  vi.spyOn(document, "visibilityState", "get").mockImplementation(() => visibility);
  fetchMock.mockReset();
  fetchMock.mockImplementation((url, init) => Promise.resolve(backend(String(url), init)));
  stubFetchBesideTimer(fetchMock);
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const flush = () => act(async () => void (await vi.advanceTimersByTimeAsync(0)));
const later = (ms = REREAD_MS) =>
  act(async () => void (await vi.advanceTimersByTimeAsync(ms)));

async function openChat() {
  const view = render(
    <MemoryRouter initialEntries={["/chat"]}>
      <App />
    </MemoryRouter>,
  );
  await flush();
  return view;
}

const box = () => screen.getByRole<HTMLTextAreaElement>("textbox");
const label = () => box().labels![0]!.textContent;
const status = () => within(screen.getByRole("main")).getByRole("status");
const log = () => screen.getByRole("region", { name: "Conversation" });
const panel = () => screen.getByRole("region", { name: "Waiting question" });
const review = () => screen.getByRole("region", { name: "Check your answers" });
const noPanel = () => {
  expect(screen.queryByRole("region", { name: "Waiting question" })).not.toBeInTheDocument();
  expect(screen.queryByRole("region", { name: "Check your answers" })).not.toBeInTheDocument();
};
const list = () => within(panel()).getByRole("listbox");
const options = () => within(list()).getAllByRole("option");
const highlighted = () => within(list()).getByRole("option", { selected: true });
const button = (name: string) => screen.getByRole("button", { name });
const prompt = (id: number) => `Invented question ${id}?`;
/** What the confirm view lists: each question and what becomes of it. */
const listed = () =>
  within(review())
    .getAllByRole("listitem")
    .map((item) => [...item.querySelectorAll("p")].map((p) => p.textContent).join(" | "));

/** A key on whatever has the focus, as from a keyboard. False if it was prevented. */
async function press(key: string, extra: KeyboardEventInit = {}) {
  const allowed = fireEvent.keyDown(document.activeElement!, { key, ...extra });
  await flush();
  return allowed;
}
/** Ctrl+Enter, which sends from the text box. */
const ctrlEnter = () => press("Enter", { ctrlKey: true });
async function keys(...pressed: string[]) {
  for (const key of pressed) {
    await press(key);
  }
}
const type = (text: string) => fireEvent.change(box(), { target: { value: text } });
async function enter(text: string) {
  type(text);
  await ctrlEnter();
}
async function click(element: HTMLElement, detail = 1) {
  fireEvent.click(element, { detail });
  await flush();
}
/** Time to read the check, before which it takes no send. */
const readCheck = () => later(500);
const caret = (from: number, to = from) => box().setSelectionRange(from, to);

const posts = () =>
  fetchMock.mock.calls
    .filter(([url, init]) => init?.method === "POST" && url !== "/api/activity/section-opens")
    .map(([url, init]) => ({ url, body: JSON.parse(init?.body as string) }));
const reads = (path: string) => fetchMock.mock.calls.filter(([url]) => url === path).length;
const post = (id: number, text: string, other?: boolean) => ({
  url: `/api/questions/${id}/answer`,
  body: other ? { text, other } : { text },
});
const sentTo = () => posts().map((p) => p.url);

const timeOut = (id: number) => {
  questions = questions.map((q) => (q.id === id ? answered(q, 1, "default") : q));
};
const remove = (id: number) => {
  questions = questions.filter((q) => q.id !== id);
};
const arrive = (...added: Question[]) => {
  questions = [...questions, ...added];
};
const TIMED_OUT = "Timed out, so the default was used and nothing of yours was sent";
const REMOVED = "It was removed, so nothing was sent";
const HAS_ANSWER = "It already has an answer, so nothing more was sent";
const GONE = "No longer waiting, so nothing is sent";

/** Holds each answer back until the test lets it through, in order. */
function holdAnswers() {
  const held: (() => void)[] = [];
  onAnswer = (q, text, other) =>
    new Promise<Response>((resolve) => held.push(() => resolve(accept(q, text, other))));
  return {
    release: () => act(async () => held.shift()!()),
  };
}

/** Holds each answer back; the test gives the reply itself. */
function deferAnswers() {
  const waiting: ((response: Response) => void)[] = [];
  onAnswer = () => new Promise<Response>((resolve) => waiting.push(resolve));
  return (response: Response) => act(async () => waiting.shift()!(response));
}

describe("Chat questions: the panel", () => {
  it("shows one waiting question above the box, with its place, and no other anywhere", async () => {
    questions = [question(1), question(2), free(3)];
    await openChat();

    expect(panel()).toHaveTextContent("waiting for your answer");
    expect(panel()).toHaveTextContent("question 1 of 3");
    expect(panel()).toHaveTextContent(prompt(1));
    expect(document.body).not.toHaveTextContent(prompt(2));
    expect(document.body).not.toHaveTextContent(prompt(3));
    expect(log()).not.toHaveTextContent(prompt(1));
    expect(panel()).toHaveTextContent(
      "↑ ↓ move · Enter or a number chooses · ← → other questions · Esc write to MILES",
    );
    // Directly above the box.
    expect(panel().nextElementSibling).toBe(box().closest("form"));
  });

  it("gives a single question no place and no way to move", async () => {
    questions = [question(1)];
    await openChat();
    expect(panel()).not.toHaveTextContent("question 1 of");
    expect(panel()).not.toHaveTextContent("other questions");
    expect(screen.queryByRole("button", { name: "next question" })).not.toBeInTheDocument();
    await keys("ArrowRight", "ArrowLeft");
    expect(panel()).toHaveTextContent(prompt(1));
  });

  it("merges resolved questions into the conversation by time, since it began", async () => {
    messages = [
      message(1, "2031-04-07T10:02:00Z", "first"),
      message(2, "2031-04-07T10:04:00Z", "second"),
    ];
    questions = [answered(question(1)), answered(question(3)), question(5)];
    await openChat();

    const text = log().textContent!;
    expect(text).not.toContain(prompt(1));
    expect(text).not.toContain(prompt(5));
    const at = ["first", prompt(3), "second"].map((part) => text.indexOf(part));
    expect(at).not.toContain(-1);
    expect(at).toEqual([...at].sort((a, b) => a - b));
  });

  it("shows a pending question older than the conversation", async () => {
    messages = [message(1, "2031-04-07T10:05:00Z", "first")];
    questions = [question(1)];
    await openChat();
    expect(panel()).toHaveTextContent(prompt(1));
  });

  it("shows the default for a question that timed out", async () => {
    questions = [question(1)];
    await openChat();
    questions = [answered(question(1), 3, "default")];
    await later();

    expect(log()).toHaveTextContent("Timed out, so the default was used: [3] 6 blocks");
    expect(status()).toHaveTextContent(`${TIMED_OUT}: ${prompt(1)}`);
    noPanel();
    expect(label()).toBe("Message to MILES");
    expect(box()).toHaveFocus();
  });

  it("shows a question that appears on a later poll, and announces it", async () => {
    await openChat();
    noPanel();
    arrive(question(1));
    // The owner's 15 seconds, written out so that changing the interval fails here.
    await later(14_999);
    noPanel();
    await later(1);

    expect(panel()).toHaveTextContent(prompt(1));
    expect(status()).toHaveTextContent(`MILES is waiting for your answer: ${prompt(1)}`);
    expect(list()).toHaveFocus();
  });

  it("doesn't re-read while the window is hidden, and does when it shows again", async () => {
    await openChat();
    visibility = "hidden";
    await later(REREAD_MS * 3);
    fireEvent(document, new Event("visibilitychange"));
    await flush();
    expect(reads("/api/questions?status=pending")).toBe(1);

    visibility = "visible";
    fireEvent(document, new Event("visibilitychange"));
    await flush();
    expect(reads("/api/questions?status=pending")).toBe(2);
  });

  it("stops re-reading once Chat is left", async () => {
    const view = await openChat();
    view.unmount();
    await later(REREAD_MS * 3);
    expect(reads("/api/questions?status=pending")).toBe(1);
  });

  it("says when the questions can't be read, and tries again", async () => {
    listFails = true;
    await openChat();
    expect(status()).toHaveTextContent("Couldn't load the questions.");

    listFails = false;
    questions = [question(1)];
    await later();
    expect(status()).not.toHaveTextContent("Couldn't load the questions.");
    expect(panel()).toHaveTextContent(prompt(1));
  });

  it("keeps the panel when a re-read fails", async () => {
    questions = [question(1)];
    await openChat();
    listFails = true;
    await later();
    expect(panel()).toHaveTextContent(prompt(1));
    expect(status()).not.toHaveTextContent("Couldn't load");
  });
});

describe("Chat questions: choosing", () => {
  it("turns the box off and puts the focus on the choices", async () => {
    questions = [question(1)];
    await openChat();

    expect(box()).toBeDisabled();
    expect(button("Send")).toBeDisabled();
    expect(label()).toBe("Choose an answer above");
    expect(list()).toHaveFocus();
    expect(list()).toHaveAccessibleName(prompt(1));
    ["[1] 2 blocks", "[2] 4 blocks", "[3] 6 blocks", "[4] Other"].forEach((name, index) =>
      expect(options()[index]).toHaveAccessibleName(name),
    );
    expect(highlighted()).toHaveAccessibleName(/^\[1\] 2 blocks/);
    expect(list()).toHaveAttribute("aria-activedescendant", highlighted().id);
    // A mark as well as the colour. Which one shows is up to the stylesheet.
    expect(highlighted().querySelector(".question-marker")).toHaveTextContent("›");
  });

  it("moves the highlight with Up and Down, stopping at the ends, and Enter chooses", async () => {
    questions = [question(1)];
    await openChat();

    await press("ArrowUp");
    expect(highlighted()).toHaveAccessibleName(/^\[1\] 2 blocks/);
    await keys("ArrowDown", "ArrowDown", "ArrowUp");
    expect(highlighted()).toHaveAccessibleName(/^\[2\] 4 blocks/);
    expect(posts()).toHaveLength(0);

    await press("Enter");
    expect(posts()).toEqual([post(1, "2")]);
    expect(log()).toHaveTextContent("Your answer: [2] 4 blocks");
    expect(status()).toHaveTextContent("Answer saved.");
    noPanel();
    expect(label()).toBe("Message to MILES");
    expect(box()).toBeEnabled();
    expect(box()).toHaveFocus();
  });

  it("chooses at once by number, and sends the position", async () => {
    questions = [question(1)];
    await openChat();
    await press("3");
    expect(posts()).toEqual([post(1, "3")]);
  });

  it("ignores a number with no choice, and keys with a modifier", async () => {
    questions = [question(1)];
    await openChat();
    await keys("5", "9", "0", "a");
    for (const modifier of ["ctrlKey", "altKey", "metaKey", "shiftKey"]) {
      await press("1", { [modifier]: true });
      await press("Enter", { [modifier]: true });
    }
    expect(posts()).toHaveLength(0);
    expect(highlighted()).toHaveAccessibleName(/^\[1\] 2 blocks/);
  });

  it("chooses with a click, but not with the second click of a double click", async () => {
    questions = [question(1)];
    await openChat();
    await click(options()[2]!, 2);
    expect(posts()).toHaveLength(0);
    await click(options()[2]!);
    expect(posts()).toEqual([post(1, "3")]);
  });

  it.each(["Enter", "2", "ArrowDown", "ArrowRight"])("ignores a held %s", async (key) => {
    questions = [question(1), question(2)];
    await openChat();
    await press(key, { repeat: true });
    expect(panel()).toHaveTextContent("question 1 of 2");
    expect(highlighted()).toHaveAccessibleName(/^\[1\] 2 blocks/);
    expect(within(panel()).queryByText("picked, not sent")).not.toBeInTheDocument();
    expect(posts()).toHaveLength(0);
  });

  it("ignores keys and clicks while an answer is being sent", async () => {
    questions = [question(1)];
    const answers = holdAnswers();
    await openChat();
    await press("2");
    await keys("1", "Enter", "ArrowDown", "Escape");
    await click(options()[0]!);

    expect(posts()).toHaveLength(1);
    expect(highlighted()).toHaveAccessibleName(/^\[2\] 4 blocks/);
    expect(options()[1]).toHaveTextContent("sending");
    expect(label()).toBe("Choose an answer above");
    await answers.release();
    expect(log()).toHaveTextContent("Your answer: [2] 4 blocks");
  });

  it("scrolls the conversation with Page Up and Page Down", async () => {
    questions = [question(1)];
    await openChat();
    Object.defineProperty(log(), "clientHeight", { value: 100 });
    log().scrollTop = 500;
    await press("PageUp");
    expect(log().scrollTop).toBe(410);
    await press("PageDown");
    expect(log().scrollTop).toBe(500);
  });

  it.each([
    ["a link in the header", () => screen.getByRole("link", { name: "Home" })],
    ["the lapse log", () => button("Log a lapse")],
  ])("leaves the focus on %s when a question arrives", async (_name, outside) => {
    await openChat();
    act(() => outside().focus());
    arrive(question(1));
    await later();
    expect(panel()).toBeInTheDocument();
    expect(outside()).toHaveFocus();
  });
});

describe("Chat questions: Other and free text", () => {
  const ownLabel = `Your own answer to: ${prompt(1)}`;

  it.each([
    ["the arrows", () => keys("ArrowDown", "ArrowDown", "ArrowDown")],
    ["its number", () => press("4")],
    ["a click", () => click(options()[3]!)],
  ])("opens the box for Other with %s, with nothing sent", async (_name, reach) => {
    questions = [question(1)];
    await openChat();
    await reach();

    expect(box()).toBeEnabled();
    expect(box()).toHaveFocus();
    expect(box()).toHaveValue("");
    expect(label()).toBe(ownLabel);
    expect(highlighted()).toHaveAccessibleName(/^\[4\] Other/);
    expect(posts()).toHaveLength(0);

    await enter("Seven, after lunch");
    expect(posts()).toEqual([post(1, "Seven, after lunch", true)]);
    expect(log()).toHaveTextContent("Your own answer: Seven, after lunch");
    expect(log()).not.toHaveTextContent("Your answer:");
    expect(box()).toHaveValue("");
    expect(label()).toBe("Message to MILES");
  });

  it("doesn't type the number that picked Other into the box", async () => {
    questions = [question(1)];
    await openChat();
    expect(await press("4")).toBe(false);
    // In the box a number is text: the key is left alone and picks nothing.
    expect(await press("2")).toBe(true);
    expect(posts()).toHaveLength(0);
    await enter("2");
    expect(posts()).toEqual([post(1, "2", true)]);
  });

  it("goes back to the choices with Up from the start of the box, keeping the words", async () => {
    questions = [question(1)];
    await openChat();
    await press("4");
    type("Seven");

    caret(2);
    expect(await press("ArrowUp")).toBe(true);
    expect(box()).toHaveFocus();
    caret(0, 3);
    await press("ArrowUp");
    expect(box()).toHaveFocus();

    caret(0);
    await press("ArrowUp");
    expect(list()).toHaveFocus();
    expect(highlighted()).toHaveAccessibleName(/^\[3\] 6 blocks/);
    expect(box()).toBeDisabled();

    await press("ArrowDown");
    expect(box()).toHaveFocus();
    expect(box()).toHaveValue("Seven");
  });

  it.each(["", "   "])("does nothing on Enter with the words '%s'", async (words) => {
    questions = [question(1)];
    await openChat();
    await press("4");
    await enter(words);
    expect(posts()).toHaveLength(0);
    expect(label()).toBe(ownLabel);
  });

  it("leaves Enter with Shift as a new line, and ignores a held Ctrl+Enter", async () => {
    questions = [free(1)];
    await openChat();
    type("Seven");
    expect(await press("Enter", { shiftKey: true })).toBe(true);
    expect(await press("Enter", { ctrlKey: true, repeat: true })).toBe(false);
    expect(posts()).toHaveLength(0);
  });

  it("answers a free-text question in the box, exactly as typed", async () => {
    questions = [free(1)];
    await openChat();
    expect(box()).toBeEnabled();
    expect(box()).toHaveFocus();
    expect(label()).toBe(`Answering: ${prompt(1)}`);
    expect(within(panel()).queryByRole("listbox")).not.toBeInTheDocument();
    expect(panel()).toHaveTextContent("Ctrl+Enter sends · Esc write to MILES");
    expect(await press("ArrowUp")).toBe(true);

    await enter("  Two Words  ");
    expect(posts()).toEqual([post(1, "  Two Words  ")]);
    expect(log()).toHaveTextContent("Your answer: Two Words");
  });

  it("keeps the words still while they are sent", async () => {
    questions = [free(1)];
    const answers = holdAnswers();
    await openChat();
    await enter("Seven");
    expect(box()).toHaveAttribute("readonly");
    await ctrlEnter();
    await press("Escape");
    fireEvent.click(button("Send"));
    expect(posts()).toHaveLength(1);
    expect(label()).toBe(`Answering: ${prompt(1)}`);
    await answers.release();
    expect(box()).not.toHaveAttribute("readonly");
    expect(box()).toHaveValue("");
  });

  it("answers with no key, when MILES itself can't be sent messages", async () => {
    ai = "no_key";
    await openChat();
    await enter("hello");
    expect(posts()).toHaveLength(0);
    expect(button("Send")).toBeDisabled();

    type("");
    questions = [free(1)];
    await later();
    expect(button("Send")).toBeEnabled();
    expect(box()).not.toHaveAccessibleDescription();
    type("Seven");
    await click(button("Send"));
    expect(posts()).toEqual([post(1, "Seven")]);
    expect(button("Send")).toBeDisabled();
  });

  it("chooses with no key too", async () => {
    ai = "no_key";
    questions = [question(1)];
    await openChat();
    await press("2");
    expect(posts()).toEqual([post(1, "2")]);
  });
});

describe("Chat questions: several", () => {
  const three = () => [question(1), question(2), free(3)];

  it("holds each pick unsent, goes on, and ends in a confirm view", async () => {
    questions = three();
    await openChat();

    await press("2");
    expect(panel()).toHaveTextContent("question 2 of 3");
    expect(panel()).toHaveTextContent(prompt(2));
    await press("4");
    expect(button("Next")).toBeEnabled();
    await enter("Own words");
    expect(panel()).toHaveTextContent("question 3 of 3");
    await enter("Invented answer");

    expect(posts()).toHaveLength(0);
    expect(listed()).toEqual([
      `${prompt(1)} | Your answer: [2] 4 blocks`,
      `${prompt(2)} | Your own answer: Own words`,
      `${prompt(3)} | Your answer: Invented answer`,
    ]);
    expect(box()).toBeDisabled();
    expect(label()).toBe("Check your answers above");
    expect(within(review()).getByRole("list")).toHaveFocus();
    expect(review()).toHaveTextContent("Enter sends · ← goes back · Esc write to MILES");

    await readCheck();
    await press("Enter");
    expect(posts()).toEqual([post(1, "2"), post(2, "Own words", true), post(3, "Invented answer")]);
    expect(status()).toHaveTextContent("3 answers saved.");
    noPanel();
    expect(label()).toBe("Message to MILES");
    expect(box()).toHaveFocus();
    expect(log()).toHaveTextContent("Your own answer: Own words");
  });

  it("goes back with Left to a pick or words that can be changed", async () => {
    questions = three();
    await openChat();
    await press("2");
    await press("ArrowLeft");
    expect(panel()).toHaveTextContent("question 1 of 3");
    expect(highlighted()).toHaveAccessibleName(/^\[2\] 4 blocks/);
    expect(highlighted()).toHaveTextContent("picked, not sent");
    await press("ArrowLeft");
    expect(panel()).toHaveTextContent("question 1 of 3");

    await press("3");
    await keys("4");
    await enter("Own words");
    await enter("First words");
    await press("ArrowLeft");
    expect(listed).toThrow();
    expect(box()).toHaveValue("First words");
    expect(panel()).toHaveTextContent("words taken, not sent");
    await enter("Changed words");
    expect(listed()[0]).toContain("[3] 6 blocks");
    expect(listed()[2]).toContain("Changed words");
  });

  it("goes past an unanswered question and leaves it waiting", async () => {
    questions = three();
    await openChat();
    await keys("ArrowRight", "1", "ArrowRight");

    expect(listed()).toEqual([
      `${prompt(1)} | No answer, so it stays waiting.`,
      `${prompt(2)} | Your answer: [1] 2 blocks`,
      `${prompt(3)} | No answer, so it stays waiting.`,
    ]);
    expect(button("send 1 answer")).toBeInTheDocument();
    await readCheck();
    await press("Enter");

    expect(posts()).toEqual([post(2, "1")]);
    expect(panel()).toHaveTextContent("question 1 of 2");
    expect(panel()).toHaveTextContent(prompt(1));
    // The same set still, so this is held too.
    await press("1");
    expect(posts()).toHaveLength(1);
  });

  it("sends nothing from a confirm view with no answers", async () => {
    questions = three();
    await openChat();
    await keys("ArrowRight", "ArrowRight", "ArrowRight");
    // The free-text question's box is empty, so Right leaves it for the confirm view.
    expect(review()).toHaveTextContent("Nothing to send. Go back to answer.");
    await readCheck();
    await press("Enter");
    await click(button("send 0 answers"));
    expect(posts()).toHaveLength(0);
    expect(review()).toBeInTheDocument();
  });

  it("doesn't send words that weren't entered", async () => {
    questions = [free(1), question(2)];
    await openChat();
    type("Half a thought");
    await press("ArrowRight");
    await keys("1");
    expect(listed()[0]).toBe(
      `${prompt(1)} | No answer: your words weren't entered with Ctrl+Enter. It stays waiting.`,
    );

    // Words changed after being entered need entering again.
    await keys("ArrowLeft", "ArrowLeft");
    await enter("Whole thought");
    await press("ArrowLeft");
    type("Whole thought, but");
    await keys("ArrowRight", "ArrowRight");
    expect(listed()[0]).toContain("weren't entered");
    await readCheck();
    await press("Enter");
    expect(posts()).toEqual([post(2, "1")]);
  });

  it("moves with Left and Right from the box only when the caret can't", async () => {
    questions = [question(1), free(2), question(3)];
    await openChat();
    await press("ArrowRight");
    type("abc");

    caret(1);
    expect(await press("ArrowLeft")).toBe(true);
    expect(await press("ArrowRight")).toBe(true);
    caret(0);
    expect(await press("ArrowRight")).toBe(true);
    caret(3);
    expect(await press("ArrowLeft")).toBe(true);
    caret(0, 3);
    await keys("ArrowLeft", "ArrowRight");
    caret(0);
    await press("ArrowLeft", { repeat: true });
    expect(panel()).toHaveTextContent("question 2 of 3");

    await press("ArrowLeft");
    expect(panel()).toHaveTextContent("question 1 of 3");
    await press("ArrowRight");
    expect(box()).toHaveValue("abc");
    caret(3);
    await press("ArrowRight");
    expect(panel()).toHaveTextContent("question 3 of 3");
  });

  it("can be driven with the mouse", async () => {
    questions = [question(1), question(2)];
    await openChat();
    expect(button("previous question")).toHaveAttribute("aria-disabled", "true");
    await click(button("next question"));
    await click(button("previous question"));
    expect(panel()).toHaveTextContent("question 1 of 2");
    await click(options()[1]!);
    // The second click of a double click doesn't pick on the next question.
    await click(options()[1]!, 2);
    expect(panel()).toHaveTextContent("question 2 of 2");
    await click(button("check answers"));
    await click(button("back"));
    expect(panel()).toHaveTextContent("question 2 of 2");
    await click(options()[0]!);
    await readCheck();
    await click(button("send 2 answers"), 2);
    expect(posts()).toHaveLength(0);
    await click(button("send 2 answers"));
    expect(posts()).toEqual([post(1, "2"), post(2, "1")]);
  });

  it("moves no further on a double click, whatever is under the second one", async () => {
    questions = [question(1), free(2), question(3)];
    await openChat();
    await click(options()[1]!);
    await click(button("next question"), 2);
    await click(button("previous question"), 2);
    expect(panel()).toHaveTextContent("question 2 of 3");
  });

  it("leaves Enter on a button to the button", async () => {
    questions = [question(1), question(2)];
    await openChat();
    await keys("1", "1");
    act(() => button("back").focus());
    expect(await press("Enter")).toBe(true);
    expect(await press("Enter", { repeat: true })).toBe(false);
    expect(posts()).toHaveLength(0);
  });

  it("still ends in the confirm view when the others drop out", async () => {
    questions = [question(1), question(2)];
    await openChat();
    remove(2);
    await later();
    await press("2");
    expect(posts()).toHaveLength(0);
    expect(listed()).toEqual([`${prompt(1)} | Your answer: [2] 4 blocks`]);
    await readCheck();
    await press("Enter");
    expect(posts()).toEqual([post(1, "2")]);
  });

  it("loses the picks when Chat is left, and the questions stay waiting", async () => {
    questions = [question(1), question(2)];
    await openChat();
    await press("2");
    await click(screen.getByRole("link", { name: "Home" }));
    await click(screen.getByRole("link", { name: "Chat" }));

    expect(panel()).toHaveTextContent("question 1 of 2");
    expect(within(panel()).queryByText("picked, not sent")).not.toBeInTheDocument();
    expect(posts()).toHaveLength(0);
  });
});

describe("Chat questions: sending a set", () => {
  async function toConfirm(count = 3) {
    questions = [question(1), question(2), question(3)].slice(0, count);
    await openChat();
    for (let id = 1; id <= count; id += 1) {
      await press(String(id));
    }
    await readCheck();
  }

  it("sends one at a time, oldest first, and nothing twice", async () => {
    await toConfirm();
    const answers = holdAnswers();
    await keys("Enter", "Enter");
    await click(button("send 3 answers"));
    expect(posts()).toEqual([post(1, "1")]);
    await keys("ArrowLeft", "Escape", "Enter");
    expect(review()).toBeInTheDocument();
    await answers.release();
    expect(posts()).toEqual([post(1, "1"), post(2, "2")]);
    await answers.release();
    await answers.release();
    expect(posts()).toEqual([post(1, "1"), post(2, "2"), post(3, "3")]);
    noPanel();
  });

  it.each(["a set", "a single question"])(
    "sends %s once for two presses before the screen has changed",
    async (what) => {
      await toConfirm(what === "a set" ? 2 : 0);
      if (what !== "a set") {
        arrive(question(1));
        await later();
      }
      holdAnswers();
      const target = document.activeElement!;
      await act(async () => {
        target.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
        target.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
      });
      expect(posts()).toHaveLength(1);
    },
  );

  it("keeps the rest after a failure, and reads before sending again", async () => {
    await toConfirm();
    onAnswer = (q, text) =>
      q.id === 2 ? Promise.reject(new TypeError("offline")) : accept(q, text);
    await press("Enter");

    expect(posts()).toEqual([post(1, "1"), post(2, "2")]);
    expect(log()).toHaveTextContent("Your answer: [1] 2 blocks");
    expect(listed()).toEqual([
      `${prompt(2)} | Your answer: [2] 4 blocks`,
      `${prompt(3)} | Your answer: [3] 6 blocks`,
    ]);
    expect(status()).toHaveTextContent("Couldn't send the answer.");
    expect(status()).toHaveTextContent("Answer saved.");

    onAnswer = accept;
    const before = reads("/api/questions/2");
    await press("Enter");
    expect(reads("/api/questions/2")).toBe(before + 1);
    expect(posts().slice(2)).toEqual([post(2, "2"), post(3, "3")]);
    expect(status()).not.toHaveTextContent("Couldn't send the answer.");
    noPanel();
  });

  it("says why the server couldn't take one, in its words", async () => {
    await toConfirm(2);
    onAnswer = () => json({ detail: "The database is busy. Try again.", code: "database_busy" }, 503);
    await press("Enter");
    expect(status()).toHaveTextContent("The database is busy. Try again.");
    expect(listed()).toHaveLength(2);
  });

  it.each(["no_matching_choice", "other_needs_text"])(
    "stops and says so if the server refuses a pick with %s",
    async (code) => {
      await toConfirm(2);
      onAnswer = () => json409(code);
      await press("Enter");

      expect(posts()).toHaveLength(1);
      expect(status()).toHaveTextContent(
        `MILES didn't accept that answer, so nothing was stored for: ${prompt(1)}`,
      );
      expect(listed()).toEqual([
        `${prompt(1)} | No answer, so it stays waiting.`,
        `${prompt(2)} | Your answer: [2] 4 blocks`,
      ]);
      onAnswer = accept;
      await press("Enter");
      expect(posts().slice(1)).toEqual([post(2, "2")]);
    },
  );

  it("drops one that got an outcome during the send, says so and sends the rest", async () => {
    await toConfirm();
    onAnswer = (q, text) => {
      if (q.id !== 2) {
        return accept(q, text);
      }
      timeOut(2);
      return json409("already_resolved");
    };
    await press("Enter");

    expect(posts()).toEqual([post(1, "1"), post(2, "2"), post(3, "3")]);
    expect(status()).toHaveTextContent(`${TIMED_OUT}: ${prompt(2)}`);
    expect(log()).toHaveTextContent("Timed out, so the default was used: [1] 2 blocks");
    noPanel();
  });

  it("drops one that times out on a re-read during the send", async () => {
    await toConfirm(2);
    const reply = deferAnswers();
    await press("Enter");
    timeOut(1);
    await later();
    // Its own reply decides, so it is still listed.
    expect(listed()).toHaveLength(2);
    onAnswer = accept;
    await reply(json409("already_resolved"));

    expect(status()).toHaveTextContent(`${TIMED_OUT}: ${prompt(1)}`);
    expect(posts()).toEqual([post(1, "1"), post(2, "2")]);
  });

  it("sends only what was reviewed when a question arrives during the send", async () => {
    await toConfirm(2);
    const answers = holdAnswers();
    await press("Enter");
    arrive(question(3));
    await later();
    await answers.release();
    await answers.release();

    expect(posts()).toEqual([post(1, "1"), post(2, "2")]);
    expect(panel()).toHaveTextContent(prompt(3));
  });
});

describe("Chat questions: changes meanwhile", () => {
  const three = () => [question(1), question(2), question(3)];

  it("adds an arrival at the end without moving the owner or the highlight", async () => {
    questions = [question(1)];
    await openChat();
    await press("ArrowDown");
    arrive(question(2));
    await later();

    expect(panel()).toHaveTextContent("question 1 of 2");
    expect(panel()).toHaveTextContent(prompt(1));
    expect(highlighted()).toHaveAccessibleName(/^\[2\] 4 blocks/);
    expect(list()).toHaveFocus();
    // Now one of several, so choosing holds it.
    await press("Enter");
    expect(posts()).toHaveLength(0);
    expect(panel()).toHaveTextContent(prompt(2));
  });

  it("keeps an arrival out of the answers already reviewed, and shows it afterwards", async () => {
    questions = [question(1), question(2)];
    await openChat();
    await keys("1", "2");
    arrive(question(3));
    await later();

    expect(listed()).toHaveLength(2);
    expect(review()).toHaveTextContent("Another question has arrived. It isn't part of this send");
    await readCheck();
    await press("Enter");
    expect(posts()).toEqual([post(1, "1"), post(2, "2")]);
    expect(panel()).toHaveTextContent(prompt(3));
    expect(within(panel()).queryByText("picked, not sent")).not.toBeInTheDocument();
  });

  it("includes an arrival once the owner has gone back and passed it", async () => {
    questions = [question(1), question(2)];
    await openChat();
    await keys("1", "2");
    arrive(question(3));
    await later();
    await keys("ArrowLeft", "ArrowRight");
    expect(panel()).toHaveTextContent("question 3 of 3");
    await press("ArrowRight");
    expect(listed()).toHaveLength(3);
  });

  it.each([
    ["timed out", timeOut, TIMED_OUT],
    ["was deleted", remove, REMOVED],
    [
      "was answered elsewhere",
      (id: number) => (questions = questions.map((q) => (q.id === id ? answered(q) : q))),
      HAS_ANSWER,
    ],
  ])(
    "drops the pick of one that %s while choosing, and says so",
    async (_name, happen, said) => {
      questions = three();
      await openChat();
      await press("2");
      await press("ArrowLeft");
      happen(1);
      await later();

      expect(status()).toHaveTextContent(`${said}: ${prompt(1)}`);
      expect(panel()).toHaveTextContent("question 1 of 2");
      expect(panel()).toHaveTextContent(prompt(2));
      expect(highlighted()).toHaveAccessibleName(/^\[1\] 2 blocks/);
      expect(within(panel()).queryByText("picked, not sent")).not.toBeInTheDocument();
      await keys("ArrowRight", "ArrowRight");
      expect(listed()).toEqual([
        `${prompt(2)} | No answer, so it stays waiting.`,
        `${prompt(3)} | No answer, so it stays waiting.`,
      ]);
    },
  );

  it("moves to the one before when the last one goes, never to the confirm view", async () => {
    questions = three();
    await openChat();
    await keys("1", "2");
    expect(panel()).toHaveTextContent("question 3 of 3");
    timeOut(3);
    await later();

    expect(panel()).toHaveTextContent("question 2 of 2");
    expect(highlighted()).toHaveAccessibleName(/^\[2\] 4 blocks/);
    expect(posts()).toHaveLength(0);
  });

  it("says nothing about an untouched one that goes, and keeps the place", async () => {
    questions = three();
    await openChat();
    await press("1");
    remove(3);
    await later();
    expect(panel()).toHaveTextContent("question 2 of 2");
    expect(status()).not.toHaveTextContent(REMOVED);
  });

  it("drops one from the confirm view, and never its pick on another", async () => {
    questions = three();
    await openChat();
    await keys("1", "2", "3");
    timeOut(2);
    await later();

    expect(listed()).toEqual([
      `${prompt(1)} | Your answer: [1] 2 blocks`,
      `${prompt(3)} | Your answer: [3] 6 blocks`,
    ]);
    expect(status()).toHaveTextContent(`${TIMED_OUT}: ${prompt(2)}`);
    await readCheck();
    await press("Enter");
    expect(posts()).toEqual([post(1, "1"), post(3, "3")]);
  });

  it("leaves the confirm view when everything listed has gone", async () => {
    questions = [question(1), question(2)];
    await openChat();
    await keys("1", "2");
    arrive(question(3));
    await later();
    timeOut(1);
    timeOut(2);
    await later();
    expect(panel()).toHaveTextContent(prompt(3));
    expect(posts()).toHaveLength(0);
  });

  it("releases the box when the question picked for Other goes before anything is typed", async () => {
    questions = [question(1)];
    await openChat();
    await press("4");
    timeOut(1);
    await later();

    expect(label()).toBe("Message to MILES");
    expect(status()).toHaveTextContent(`${TIMED_OUT}: ${prompt(1)}`);
    noPanel();
  });

  it.each([
    ["own words", () => question(1), () => press("4")],
    ["a free-text answer", () => free(1), () => flush()],
  ])("keeps %s in sight when the question times out, and sends nothing", async (_n, make, open) => {
    questions = [make(), question(2)];
    await openChat();
    await open();
    type("something private");
    timeOut(1);
    await later();

    expect(label()).toBe(`${GONE}: ${prompt(1)}`);
    expect(box()).toHaveValue("something private");
    expect(box()).toBeEnabled();
    // The next question shows, but takes no keys or clicks yet.
    expect(panel()).toHaveTextContent("Empty the box to answer this one.");
    await click(options()[0]!);
    await ctrlEnter();
    await ctrlEnter();
    expect(posts()).toHaveLength(0);
    expect(status()).toHaveTextContent("That question already has an outcome.");
    expect(box()).toHaveValue("something private");

    type("something priv");
    expect(label()).toBe(`${GONE}: ${prompt(1)}`);
    type("");
    expect(label()).toBe("Choose an answer above");
    expect(status()).not.toHaveTextContent("That question already has an outcome.");
    expect(list()).toHaveFocus();
    await press("Enter");
    expect(posts()).toHaveLength(0);
    await keys("ArrowRight");
    expect(listed()).toEqual([`${prompt(2)} | Your answer: [1] 2 blocks`]);
  });

  it("keeps words in sight when their question is deleted, until Esc takes them", async () => {
    questions = [free(1)];
    await openChat();
    type("something private");
    remove(1);
    await later();
    await ctrlEnter();
    expect(posts()).toHaveLength(0);
    noPanel();

    await press("Escape");
    expect(label()).toBe("Message to MILES");
    expect(box()).toHaveValue("something private");
    await ctrlEnter();
    expect(sentTo()).toEqual(["/api/chat/messages"]);
  });

  it("drops words that are out of sight when their question goes", async () => {
    questions = [question(1), question(2)];
    await openChat();
    await press("4");
    type("Seven");
    caret(0);
    await press("ArrowUp");
    timeOut(1);
    await later();

    expect(label()).toBe("Choose an answer above");
    expect(box()).toHaveValue("");
    expect(status()).toHaveTextContent(`${TIMED_OUT}: ${prompt(1)}`);
  });

  it("keeps words that time out during their send", async () => {
    questions = [free(1)];
    const reply = deferAnswers();
    await openChat();
    await enter("something private");
    timeOut(1);
    await later();
    await reply(json409("already_resolved"));

    expect(box()).toHaveValue("something private");
    expect(label()).toBe(`${GONE}: ${prompt(1)}`);
    expect(status()).toHaveTextContent(`${TIMED_OUT}: ${prompt(1)}`);
  });

  it("says so when a choice gets an outcome during its send", async () => {
    questions = [question(1)];
    await openChat();
    onAnswer = () => {
      timeOut(1);
      return json409("already_resolved");
    };
    await press("2");
    expect(status()).toHaveTextContent(`${TIMED_OUT}: ${prompt(1)}`);
    expect(log()).toHaveTextContent("Timed out, so the default was used: [1] 2 blocks");
    noPanel();
    expect(box()).toHaveFocus();
  });

  it("drops the failure line when the box moves to another question", async () => {
    questions = [question(1), question(2)];
    onAnswer = () => Promise.reject(new TypeError("offline"));
    await openChat();
    await keys("1", "1");
    await readCheck();
    await press("Enter");
    expect(status()).toHaveTextContent("Couldn't send the answer.");
    await press("ArrowLeft");
    expect(status()).not.toHaveTextContent("Couldn't send the answer.");
  });

  it("drops the failure line when a timeout moves the box on", async () => {
    questions = [question(1)];
    onAnswer = () => Promise.reject(new TypeError("offline"));
    await openChat();
    await press("1");
    expect(status()).toHaveTextContent("Couldn't send the answer.");
    timeOut(1);
    arrive(question(2));
    await later();
    expect(panel()).toHaveTextContent(prompt(2));
    expect(status()).not.toHaveTextContent("Couldn't send the answer.");
  });

  it("shows nothing of a timed-out question's choices above the box", async () => {
    const colours = [
      { number: 1, value: "red", label: "Red" },
      { number: 2, value: "Other", label: "Other" },
    ];
    questions = [question(1, { choices: colours }), question(2)];
    await openChat();
    timeOut(1);
    await later();
    expect(panel()).not.toHaveTextContent("Red");
    await press("2");
    await press("ArrowRight");
    expect(listed()).toEqual([`${prompt(2)} | Your answer: [2] 4 blocks`]);
  });

  it("reads the question again before re-sending after a failure", async () => {
    questions = [question(1)];
    onAnswer = () => json({ detail: "The database is busy. Try again.", code: "database_busy" }, 503);
    await openChat();
    await press("2");
    expect(status()).toHaveTextContent("The database is busy. Try again.");
    expect(highlighted()).toHaveAccessibleName(/^\[2\] 4 blocks/);

    // The first answer was stored after all.
    questions = [answered(question(1))];
    await press("2");
    expect(posts()).toHaveLength(1);
    expect(status()).toHaveTextContent(`${HAS_ANSWER}: ${prompt(1)}`);
    expect(log()).toHaveTextContent("Your answer: [2] 4 blocks");
  });

  it("re-sends when the question is still waiting after a failure", async () => {
    questions = [question(1)];
    onAnswer = () => Promise.reject(new TypeError("offline"));
    await openChat();
    await press("2");
    expect(status()).toHaveTextContent("Couldn't send the answer.");

    onAnswer = accept;
    await press("Enter");
    expect(posts()).toHaveLength(2);
    expect(log()).toHaveTextContent("Your answer: [2] 4 blocks");
  });

  it("sends nothing more after a lost reply to an answer that was stored", async () => {
    questions = [free(1), question(2)];
    onAnswer = (q, text) => {
      accept(q, text);
      return json({ detail: "The database is busy.", code: "database_busy" }, 503);
    };
    await openChat();
    await enter("Seven");
    await press("1");
    await readCheck();
    await press("Enter");
    expect(posts()).toEqual([post(1, "Seven")]);
    expect(status()).toHaveTextContent(`${HAS_ANSWER}: ${prompt(1)}`);

    await press("Enter");
    expect(posts().slice(1)).toEqual([post(2, "1")]);
  });
});

describe("Chat questions: Esc and messages", () => {
  const paused = "Writing to MILES. Esc on an empty box returns to the question.";

  it("leaves the choices for a message, and returns on an empty box", async () => {
    questions = [question(1)];
    await openChat();
    await press("Escape");

    expect(label()).toBe("Message to MILES");
    expect(box()).toBeEnabled();
    expect(box()).toHaveFocus();
    expect(panel()).toHaveTextContent(paused);
    expect(within(list()).queryByRole("option", { selected: true })).not.toBeInTheDocument();

    type("hello");
    await press("Escape");
    expect(label()).toBe("Message to MILES");
    type("");
    await press("Escape");
    expect(label()).toBe("Choose an answer above");
    expect(list()).toHaveFocus();
    expect(posts()).toHaveLength(0);
  });

  it("sends the next message to MILES, then the question takes over again", async () => {
    questions = [question(1)];
    await openChat();
    await press("Escape");
    await enter("2");
    expect(sentTo()).toEqual(["/api/chat/messages"]);
    expect(label()).toBe("Choose an answer above");
    expect(list()).toHaveFocus();
  });

  it("answers with a click after Esc on an empty box", async () => {
    questions = [question(1)];
    await openChat();
    await press("Escape");
    await click(options()[1]!);
    expect(posts()).toEqual([post(1, "2")]);
  });

  it("keeps a numbered pick when Esc takes the words for Other", async () => {
    questions = [question(1), question(2)];
    await openChat();
    await keys("2", "ArrowLeft", "4");
    await enter("Own words");
    await press("ArrowLeft");
    expect(panel()).toHaveTextContent("words taken, not sent");
    caret(0);
    await keys("ArrowUp", "2", "ArrowLeft", "ArrowDown", "ArrowDown");
    await press("Escape");
    expect(box()).toHaveValue("Own words");
    type("");
    await press("Escape");
    expect(options()[1]).toHaveTextContent("picked, not sent");
    await press("ArrowRight");
    await press("ArrowRight");
    expect(listed()[0]).toBe(`${prompt(1)} | Your answer: [2] 4 blocks`);
  });

  it.each([
    ["own words", () => [question(1)], () => press("4")],
    ["a free-text answer", () => [free(1)], () => flush()],
  ])("takes %s along to MILES with Esc", async (_name, make, open) => {
    questions = make();
    await openChat();
    await open();
    type("Seven");
    await press("Escape");

    expect(label()).toBe("Message to MILES");
    expect(box()).toHaveValue("Seven");
    type("");
    await press("Escape");
    // Once taken along, they aren't the question's any more.
    expect(box()).toHaveValue("");
  });

  it("returns to the same place with the picks, from a question or the confirm view", async () => {
    questions = [question(1), question(2)];
    await openChat();
    await keys("3", "Escape");
    expect(panel()).toHaveTextContent("question 2 of 2");
    expect(screen.queryByRole("button", { name: "next question" })).not.toBeInTheDocument();
    await press("Escape");
    await press("1");
    await press("Escape");
    expect(label()).toBe("Message to MILES");
    expect(screen.queryByRole("button", { name: /send \d/ })).not.toBeInTheDocument();
    await enter("hello");
    expect(listed()).toEqual([
      `${prompt(1)} | Your answer: [3] 6 blocks`,
      `${prompt(2)} | Your answer: [1] 2 blocks`,
    ]);
    expect(sentTo()).toEqual(["/api/chat/messages"]);
  });

  it.each([
    ["sent", () => ctrlEnter()],
    ["emptied", () => Promise.resolve(type(""))],
  ])("keeps a message being typed until it is %s", async (_name, finish) => {
    await openChat();
    type("a message");
    arrive(question(1));
    await later();

    expect(label()).toBe("Message to MILES");
    expect(box()).toBeEnabled();
    expect(box()).toHaveFocus();
    expect(panel()).toHaveTextContent("Writing to MILES. Send or empty the box to answer.");
    // Neither a click nor Esc takes the box from the message.
    await click(options()[0]!);
    await press("Escape");
    expect(box()).toHaveValue("a message");
    expect(posts()).toHaveLength(0);

    await finish();
    expect(label()).toBe("Choose an answer above");
    expect(list()).toHaveFocus();
  });

  /** Sends a message whose failure the test delivers. */
  async function sendFailingLater(text: string) {
    let fail: (response: Response) => void = () => {};
    fetchMock.mockImplementation((url, init) =>
      String(url) === "/api/chat/messages"
        ? new Promise<Response>((resolve) => (fail = resolve))
        : Promise.resolve(backend(String(url), init)),
    );
    await enter(text);
    return () => act(async () => fail(json409("no_api_key")));
  }

  const NOT_BACK = "It comes back when the box is free for a message: press Esc.";

  it.each([
    ["choices", () => question(1)],
    ["an empty free-text box", () => free(1)],
  ])("keeps a failed message out of %s until Esc", async (_name, make) => {
    await openChat();
    const fail = await sendFailingLater("a private message");
    arrive(make());
    await later();
    await fail();

    expect(box()).toHaveValue("");
    expect(status()).toHaveTextContent(NOT_BACK);
    expect(sentTo()).toEqual(["/api/chat/messages"]);
    await press("Escape");
    expect(box()).toHaveValue("a private message");
    expect(label()).toBe("Message to MILES");
    expect(status()).not.toHaveTextContent("It comes back");
  });

  it("brings a failed message back once the answering is done", async () => {
    await openChat();
    const fail = await sendFailingLater("a message");
    arrive(free(1));
    await later();
    type("Seven");
    await fail();
    expect(box()).toHaveValue("Seven");
    await ctrlEnter();

    expect(posts().at(-1)).toEqual(post(1, "Seven"));
    expect(box()).toHaveValue("a message");
    expect(label()).toBe("Message to MILES");
  });
});

describe("Chat questions: while they load", () => {
  /** Opens Chat with the first read of the questions held back until released. */
  async function openUnread() {
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => (release = resolve));
    fetchMock.mockImplementation(async (url, init) => {
      if (String(url).startsWith("/api/questions?")) {
        await gate;
      }
      return backend(String(url), init);
    });
    await openChat();
    return async () => {
      await act(async () => release());
      await flush();
    };
  }

  it("keeps text typed before the read a message, and says so throughout", async () => {
    questions = [question(1)];
    const read = await openUnread();
    type("2");
    expect(label()).toBe("Message to MILES");
    await ctrlEnter();
    expect(posts()).toHaveLength(0);

    await read();
    expect(label()).toBe("Message to MILES");
    expect(box()).toHaveValue("2");
    expect(panel()).toHaveTextContent("Send or empty the box to answer.");
    await ctrlEnter();
    expect(sentTo()).toEqual(["/api/chat/messages"]);
    expect(label()).toBe("Choose an answer above");
  });

  it("keeps it a message when the first read fails", async () => {
    listFails = true;
    const read = await openUnread();
    await enter("a message");
    expect(posts()).toHaveLength(0);
    await read();
    listFails = false;
    questions = [question(1)];
    await later();

    expect(label()).toBe("Message to MILES");
    await ctrlEnter();
    expect(sentTo()).toEqual(["/api/chat/messages"]);
  });

  it("aims the next message at MILES after Esc on an empty box", async () => {
    questions = [question(1)];
    const read = await openUnread();
    await press("Escape");
    await read();

    expect(label()).toBe("Message to MILES");
    await enter("something private");
    expect(sentTo()).toEqual(["/api/chat/messages"]);
  });

  it("returns to the question with a second Esc on an empty box", async () => {
    questions = [question(1)];
    const read = await openUnread();
    await keys("Escape", "Escape");
    await read();
    expect(label()).toBe("Choose an answer above");
  });

  it("stays with MILES on a second Esc while the box holds text", async () => {
    questions = [question(1)];
    const read = await openUnread();
    type("something private");
    await keys("Escape", "Escape");
    await read();
    type("");
    expect(label()).toBe("Message to MILES");
  });

  it("stays with MILES when text kept by Esc is then deleted", async () => {
    questions = [question(1)];
    const read = await openUnread();
    type("something");
    await press("Escape");
    type("");
    await read();

    expect(label()).toBe("Message to MILES");
    await enter("something private");
    expect(sentTo()).toEqual(["/api/chat/messages"]);
  });

  it.each(["fails", "finds nothing"])("keeps Esc from before a read that %s", async (how) => {
    listFails = how === "fails";
    const read = await openUnread();
    await press("Escape");
    await read();
    listFails = false;
    questions = [question(1)];
    await later();

    expect(label()).toBe("Message to MILES");
    await enter("something private");
    expect(sentTo()).toEqual(["/api/chat/messages"]);
  });
});

describe("Chat questions: a click after Esc", () => {
  const ownLabel = `Your own answer to: ${prompt(1)}`;

  it("returns the box to Other, so the words are the answer and not a message", async () => {
    questions = [question(1)];
    await openChat();
    await press("Escape");
    await click(options()[3]!);

    expect(label()).toBe(ownLabel);
    expect(box()).toHaveFocus();
    await enter("my own words");
    expect(posts()).toEqual([post(1, "my own words", true)]);
  });

  it("returns the box to each of several questions and to the check", async () => {
    questions = [question(1), question(2)];
    await openChat();
    await press("Escape");
    await click(options()[1]!);
    expect(panel()).toHaveTextContent("question 2 of 2");
    expect(label()).toBe("Choose an answer above");
    expect(list()).toHaveFocus();

    await press("Escape");
    await click(options()[0]!);
    expect(label()).toBe("Check your answers above");
    expect(within(review()).getByRole("list")).toHaveFocus();
    expect(posts()).toHaveLength(0);
  });

  it("lets the next question to arrive take the box", async () => {
    questions = [question(1)];
    await openChat();
    await press("Escape");
    await click(options()[1]!);
    expect(posts()).toEqual([post(1, "2")]);

    arrive(question(2));
    await later();
    expect(label()).toBe("Choose an answer above");
    expect(list()).toHaveFocus();
  });

  it.each([1, 3])("ignores a click on choice %i while a message is in the box", async (index) => {
    questions = [question(1)];
    await openChat();
    await press("Escape");
    type("private");
    await click(options()[index]!);

    expect(posts()).toHaveLength(0);
    expect(box()).toHaveValue("private");
    expect(label()).toBe("Message to MILES");
    expect(list()).toHaveAttribute("aria-disabled", "true");
  });

  it("never lets a click take the focus to a paused list", async () => {
    questions = [question(1), question(2)];
    await openChat();
    // Not paused: the browser may focus the list it was clicked in.
    expect(fireEvent.mouseDown(options()[0]!)).toBe(true);
    await press("Escape");
    expect(fireEvent.mouseDown(options()[0]!)).toBe(false);
    type("private");
    expect(fireEvent.mouseDown(list())).toBe(false);

    type("");
    await press("Escape");
    await keys("1", "1");
    expect(fireEvent.mouseDown(within(review()).getByRole("list"))).toBe(true);
    await press("Escape");
    expect(fireEvent.mouseDown(within(review()).getByRole("list"))).toBe(false);
  });

  it("marks the choices disabled only while a click does nothing", async () => {
    questions = [question(1)];
    await openChat();
    expect(list()).toHaveAttribute("aria-disabled", "false");
    await press("Escape");
    expect(list()).toHaveAttribute("aria-disabled", "false");
    type("private");
    expect(list()).toHaveAttribute("aria-disabled", "true");
  });
});

describe("Chat questions: the pause before the check takes Enter", () => {
  async function toCheck() {
    questions = [question(1), question(2)];
    await openChat();
    await keys("1", "2");
  }

  it("ignores Enter for half a second, then sends", async () => {
    await toCheck();
    await later(8);
    await press("Enter");
    await later(491);
    await press("Enter");
    expect(posts()).toHaveLength(0);
    expect(review()).toBeInTheDocument();

    await later(1);
    await press("Enter");
    expect(posts()).toEqual([post(1, "1"), post(2, "2")]);
  });

  it("ignores a click on the send button in that time", async () => {
    await toCheck();
    await later(499);
    await click(button("send 2 answers"));
    expect(posts()).toHaveLength(0);
    await later(1);
    await click(button("send 2 answers"));
    expect(posts()).toHaveLength(2);
  });

  it.each([
    ["the box", [question(1), free(2)], async () => (await press("1"), await enter("Words"))],
    ["the button", [question(1), question(2)], async () => {
      await press("1");
      await click(button("check answers"));
    }],
    ["the Right key", [question(1), question(2)], () => keys("1", "ArrowRight")],
  ] as const)("waits when %s opened the check", async (_name, waiting, open) => {
    questions = [...waiting];
    await openChat();
    await open();
    expect(review()).toBeInTheDocument();
    await press("Enter");
    expect(posts()).toHaveLength(0);
  });

  it("waits again when a sent message brings the check back", async () => {
    await toCheck();
    await later(500);
    await press("Escape");
    await enter("hello");
    expect(review()).toBeInTheDocument();
    await press("Enter");
    expect(sentTo()).toEqual(["/api/chat/messages"]);
  });

  it("doesn't start again for a question that arrives at the check", async () => {
    await toCheck();
    arrive(question(3));
    await later();
    await press("Enter");
    expect(posts()).toHaveLength(2);
  });
});

describe("Chat questions: a key held to choose", () => {
  it.each([
    ["a free-text box that follows", [question(1), free(2)], "2"],
    ["the box for Other", [question(1)], "4"],
  ] as const)("doesn't repeat into %s", async (_name, waiting, digit) => {
    questions = [...waiting];
    await openChat();
    await press(digit);
    expect(box()).toHaveFocus();
    expect(await press(digit, { repeat: true })).toBe(false);
    expect(await press(digit, { repeat: true })).toBe(false);

    // Let go and pressed again, it is text, and may repeat.
    expect(await press(digit)).toBe(true);
    expect(await press(digit, { repeat: true })).toBe(true);
  });

  it("leaves other held keys to the box", async () => {
    questions = [question(1), free(2)];
    await openChat();
    await press("2");
    expect(await press("a", { repeat: true })).toBe(true);
  });

  it("doesn't repeat into the message box once a single question is answered", async () => {
    questions = [question(1)];
    await openChat();
    await press("2");
    expect(box()).toHaveFocus();
    expect(await press("2", { repeat: true })).toBe(false);
  });
});

describe("Chat questions: the keys line with words typed", () => {
  it("says where the caret must be for the arrows to leave the box", async () => {
    questions = [question(1), question(2)];
    await openChat();
    await press("4");
    expect(panel()).toHaveTextContent("↑ back to the choices · ← → other questions");

    type("Seven");
    expect(panel()).toHaveTextContent(
      "Ctrl+Enter takes your words · at the start: ↑ choices, ← previous · at the end: → next · " +
        "Esc write to MILES",
    );
  });

  it("names only the arrows that do something", async () => {
    questions = [question(1)];
    await openChat();
    await press("4");
    type("Seven");
    expect(panel()).toHaveTextContent(
      "Ctrl+Enter sends · at the start: ↑ choices · Esc write to MILES",
    );
  });
});

describe("Chat questions: fitting a small window", () => {
  /** jsdom has no layout, so the sizes the panel reads are given to it. */
  function questionTaller(than: number) {
    vi.spyOn(HTMLElement.prototype, "scrollHeight", "get").mockImplementation(function (
      this: HTMLElement,
    ) {
      return this.classList.contains("question-prompt") ? than : 0;
    });
    vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockImplementation(function (
      this: HTMLElement,
    ) {
      return this.classList.contains("question-prompt") ? 72 : 0;
    });
  }
  const text = () => panel().querySelector<HTMLElement>(".question-prompt")!;

  it("focuses the choices and the check without scrolling to them", async () => {
    const focus = vi.spyOn(HTMLElement.prototype, "focus");
    questions = [question(1), question(2)];
    await openChat();
    const focused = () => focus.mock.contexts.map((element, at) => [element, focus.mock.calls[at]]);
    expect(focused()).toContainEqual([list(), [{ preventScroll: true }]]);

    await keys("1", "1");
    const answers = within(review()).getByRole("list");
    expect(focused()).toContainEqual([answers, [{ preventScroll: true }]]);
  });

  it("scrolls the list alone to keep the highlighted choice in sight", async () => {
    // Three choices of 30px show in a list of 90px; each is where the list's scroll puts it.
    vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(30);
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (
      this: HTMLElement,
    ) {
      if (this.getAttribute("role") === "option") {
        const at = [...this.parentElement!.children].indexOf(this);
        const top = 100 + 30 * at - this.parentElement!.scrollTop;
        return { top, bottom: top + 30 } as DOMRect;
      }
      return { top: 100, bottom: 190 } as DOMRect;
    });
    questions = [question(1)];
    await openChat();
    expect(list().scrollTop).toBe(0);
    // The list never gets shorter than the highlighted choice.
    expect(list().style.minHeight).toBe("30px");

    await keys("ArrowDown", "ArrowDown", "ArrowDown");
    expect(list().scrollTop).toBe(30);
    expect(panel().scrollTop).toBe(0);
    await keys("ArrowUp", "ArrowUp", "ArrowUp");
    expect(list().scrollTop).toBe(0);
  });

  it("lets a question that doesn't all show be reached and scrolled by keyboard", async () => {
    questionTaller(400);
    questions = [question(1), question(2)];
    await openChat();
    expect(text()).toHaveAttribute("tabindex", "0");
    expect(panel()).toHaveTextContent("Shift+Tab to read the whole question");

    act(() => text().focus());
    expect(panel()).toHaveTextContent(
      "↑ ↓ scroll the question · Tab moves on · ← → other questions · Esc write to MILES",
    );
    // Up and Down are left to the browser, which scrolls, and the highlight stays.
    expect(await press("ArrowDown")).toBe(true);
    expect(await press("ArrowUp")).toBe(true);
    expect(highlighted()).toHaveTextContent("[1] 2 blocks");

    act(() => list().focus());
    expect(panel()).toHaveTextContent("Shift+Tab to read the whole question");
    await press("ArrowDown");
    expect(highlighted()).toHaveTextContent("[2] 4 blocks");
  });

  it("leaves a question that all shows out of the way of the keys", async () => {
    questionTaller(72);
    questions = [question(1)];
    await openChat();
    expect(text()).not.toHaveAttribute("tabindex");
    expect(panel()).not.toHaveTextContent("Shift+Tab");
  });

  it("says on Other's own line that its words were taken", async () => {
    questions = [question(1), question(2)];
    await openChat();
    await press("4");
    await enter("Seven");
    await press("ArrowLeft");
    expect(options()[3]).toHaveTextContent("[4] Otherwords taken, not sent");
  });
});

describe("Chat questions: after a dialog closes", () => {
  let restore: () => void;
  beforeEach(() => {
    restore = standInForModalDialogs();
  });
  afterEach(() => restore());

  const openPalette = () => press("k", { ctrlKey: true });
  async function openLapseDialog() {
    await openPalette();
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "lapse" } });
    await press("Enter");
    expect(screen.getByRole("dialog", { name: "Log a lapse" })).toBeInTheDocument();
  }

  it.each([
    ["the palette", openPalette],
    ["the lapse dialog", openLapseDialog],
  ])("moves the focus to the choices when %s closes onto the box", async (_name, open) => {
    await openChat();
    expect(box()).toHaveFocus();
    await open();
    arrive(question(1));
    await later();
    await press("Escape");

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(list()).toHaveFocus();
    await press("2");
    expect(posts()).toEqual([post(1, "2")]);
  });

  it("moves it to the check when that is what's showing", async () => {
    questions = [question(1), question(2)];
    await openChat();
    await keys("1", "2");
    act(() => (document.activeElement as HTMLElement).blur());
    await openPalette();
    await press("Escape");
    expect(within(review()).getByRole("list")).toHaveFocus();
  });

  it("moves it to the box when nothing had it and no question waits", async () => {
    await openChat();
    act(() => box().blur());
    await openPalette();
    await press("Escape");
    expect(box()).toHaveFocus();
  });

  /** A bare dialog, for the states the app's own two pass through only for a moment. */
  function addDialog() {
    const dialog = document.body.appendChild(document.createElement("dialog"));
    dialog.setAttribute("open", "");
    return dialog;
  }

  it("takes it from a dialog that has closed but is still there", async () => {
    questions = [question(1)];
    await openChat();
    const dialog = addDialog();
    const inside = dialog.appendChild(document.createElement("button"));
    inside.focus();
    dialog.removeAttribute("open");
    await flush();
    expect(list()).toHaveFocus();
    dialog.remove();
  });

  it("moves nothing while another dialog is open", async () => {
    questions = [question(1)];
    await openChat();
    const [closing, staying] = [addDialog(), addDialog()];
    act(() => list().blur());
    closing.removeAttribute("open");
    await flush();
    expect(document.body).toHaveFocus();
    closing.remove();
    staying.remove();
  });

  it("leaves it on the control the dialog was opened from", async () => {
    await openChat();
    act(() => button("Log a lapse").focus());
    await click(button("Log a lapse"));
    arrive(question(1));
    await later();
    await press("Escape");
    expect(button("Log a lapse")).toHaveFocus();
  });
});

describe("the send key in the text box", () => {
  /** A key on the box that reaches the browser, or not: false means no new line. */
  const enterKey = (extra: KeyboardEventInit = {}) => press("Enter", extra);
  const WORDS = "Invented first line\nsecond line";

  /** Enter on a focused button, which a browser turns into a click. */
  async function enterOn(name: string) {
    button(name).focus();
    await press("Enter");
    await click(button(name));
  }

  it.each([
    ["a free-text answer", () => [free(1)], async () => {}, post(1, "Seven")],
    ["words for Other", () => [question(1)], () => press("4"), post(1, "Seven", true)],
  ])("sends %s with Ctrl+Enter, and Enter starts a new line", async (_name, waiting, open, sent) => {
    questions = waiting();
    await openChat();
    await open();
    type("Seven");

    expect(await enterKey()).toBe(true);
    expect(posts()).toHaveLength(0);
    expect(await enterKey({ ctrlKey: true })).toBe(false);
    expect(posts()).toEqual([sent]);
  });

  it("sends a message with Ctrl+Enter, and Enter starts a new line", async () => {
    await openChat();
    type(WORDS);

    expect(await enterKey()).toBe(true);
    expect(posts()).toHaveLength(0);
    await ctrlEnter();
    expect(posts().map((p) => p.body.text)).toEqual([WORDS]);
  });

  it("starts a new line with Enter for words whose question has gone", async () => {
    questions = [free(1)];
    await openChat();
    type("Seven");
    timeOut(1);
    await later();

    expect(await enterKey()).toBe(true);
    expect(status()).not.toHaveTextContent("already has an outcome");
    await ctrlEnter();
    expect(status()).toHaveTextContent("That question already has an outcome.");
    expect(posts()).toHaveLength(0);
  });

  it.each([
    ["Shift", { shiftKey: true }],
    ["Ctrl and Shift", { ctrlKey: true, shiftKey: true }],
    ["AltGr", { ctrlKey: true, altKey: true }],
    ["Ctrl and Meta", { ctrlKey: true, metaKey: true }],
    ["Meta", { metaKey: true }],
  ])("leaves Enter with %s to the browser", async (_name, modifiers) => {
    await openChat();
    type("a message");
    expect(await enterKey(modifiers)).toBe(true);
    expect(posts()).toHaveLength(0);
  });

  it("doesn't send while an input method is composing, or on a repeat", async () => {
    await openChat();
    type("a message");
    await enterKey({ ctrlKey: true, isComposing: true });
    expect(await enterKey({ ctrlKey: true, repeat: true })).toBe(false);
    expect(posts()).toHaveLength(0);
  });

  it("sends a message once for a doubled Ctrl+Enter", async () => {
    fetchMock.mockImplementation((url, init) =>
      String(url) === "/api/chat/messages"
        ? new Promise<Response>(() => {})
        : Promise.resolve(backend(String(url), init)),
    );
    await openChat();
    type("a message");
    await ctrlEnter();
    type("another");
    await ctrlEnter();
    expect(sentTo()).toEqual(["/api/chat/messages"]);
  });

  it("does nothing with Ctrl+Enter on the choices or the check", async () => {
    questions = [question(1), question(2)];
    await openChat();
    await ctrlEnter();
    expect(panel()).toHaveTextContent("question 1 of 2");
    await keys("1", "1");
    await readCheck();
    await ctrlEnter();
    expect(posts()).toHaveLength(0);
  });

  it("doesn't send the check that a held or doubled Ctrl+Enter opened", async () => {
    questions = [question(1), free(2)];
    await openChat();
    await press("1");
    type("Seven");
    await ctrlEnter();
    expect(review()).toBeInTheDocument();

    await enterKey({ ctrlKey: true, repeat: true });
    await ctrlEnter();
    await readCheck();
    await enterKey({ ctrlKey: true, repeat: true });
    // Ctrl let go first, with Enter still down.
    await enterKey({ repeat: true });
    await ctrlEnter();
    expect(posts()).toHaveLength(0);
  });

  it.each([
    ["a choice in a set", () => [question(1), free(2)]],
    ["a single question", () => [question(1)]],
  ])(
    "adds no line for an Enter held or pressed twice after choosing %s",
    async (_name, waiting) => {
      questions = waiting();
      await openChat();
      await press("Enter");
      expect(box()).toHaveFocus();

      expect(await enterKey({ repeat: true })).toBe(false);
      await later(499);
      expect(await enterKey()).toBe(false);
      expect(await enterKey({ repeat: true })).toBe(false);
      await later(500);
      expect(await enterKey()).toBe(true);
    },
  );

  it("adds no line for a second Enter after sending from the check", async () => {
    questions = [question(1), question(2)];
    await openChat();
    await keys("1", "1");
    await readCheck();
    await press("Enter");
    expect(box()).toHaveFocus();
    expect(await enterKey({ repeat: true })).toBe(false);
    expect(await enterKey()).toBe(false);
  });

  it("adds no line for a second Enter after a button led to the box", async () => {
    questions = [free(1), question(2)];
    await openChat();
    await press("ArrowRight");
    await enterOn("previous question");
    expect(box()).toHaveFocus();
    expect(await enterKey()).toBe(false);
  });

  it.each(["Try again", "Clear chat"])(
    "adds no line for a second Enter after %s",
    async (what) => {
      messages = [{ ...message(1, "2031-04-07T09:00:00Z", "hello"), reply_status: "failed" }];
      standInForModalDialogs();
      await openChat();
      await enterOn(what);
      if (what !== "Try again") {
        await enterOn("Clear");
      }
      expect(box()).toHaveFocus();
      expect(await enterKey({ repeat: true })).toBe(false);
      expect(await enterKey()).toBe(false);
    },
  );

  it("adds no line for an Enter still held after Ctrl+Enter, once Ctrl is let go", async () => {
    questions = [free(1), free(2)];
    await openChat();
    type("Seven");
    await ctrlEnter();
    expect(label()).toBe(`Answering: ${prompt(2)}`);
    expect(await enterKey({ repeat: true })).toBe(false);
  });

  it("lets a held Enter that began in the box go on adding lines", async () => {
    await openChat();
    expect(await enterKey()).toBe(true);
    expect(await enterKey({ repeat: true })).toBe(true);
  });

  it.each([
    ["a number chose", () => press("1")],
    ["a key was typed", async () => (await press("Enter"), await press("a"))],
    ["the box was clicked", async () => (await press("Enter"), fireEvent.pointerDown(box()))],
    [
      "text was put in",
      async () => (await press("Enter"), type("pasted")),
    ],
  ])("takes a deliberate Enter at once after %s", async (_name, act_) => {
    questions = [question(1), free(2)];
    await openChat();
    await act_();
    expect(box()).toHaveFocus();
    expect(await enterKey()).toBe(true);
  });

  it("sends nothing for a message of only new lines and spaces, which isn't one", async () => {
    await openChat();
    type("\n \n");
    await ctrlEnter();
    expect(posts()).toHaveLength(0);

    // Nor does it keep the box from a question.
    arrive(question(1));
    await later();
    expect(label()).toBe("Choose an answer above");
    await press("Escape");
    await press("Escape");
    expect(label()).toBe("Choose an answer above");
  });

  it("takes no words of only new lines, and keeps none from a question that goes", async () => {
    questions = [free(1), free(2)];
    await openChat();
    type("\n\n");
    await ctrlEnter();
    expect(panel()).toHaveTextContent("question 1 of 2");
    timeOut(1);
    await later();
    expect(label()).toBe(`Answering: ${prompt(2)}`);
  });

  it("releases the box when the words of a gone question are cut to new lines", async () => {
    questions = [free(1)];
    await openChat();
    type("Seven");
    timeOut(1);
    await later();
    type("\n");
    expect(label()).toBe("Message to MILES");
  });

  it("keeps several lines back and forward, on the check, when sent and shown", async () => {
    questions = [free(1), question(2)];
    await openChat();
    type(WORDS);
    await ctrlEnter();
    await press("4");
    type(WORDS);
    await press("ArrowLeft");
    // Left only leaves the box from the very start.
    expect(label()).toBe(`Your own answer to: ${prompt(2)}`);
    caret(0);
    await press("ArrowLeft");
    expect(box()).toHaveValue(WORDS);
    caret(WORDS.length);
    await press("ArrowRight");
    expect(box()).toHaveValue(WORDS);
    await ctrlEnter();

    expect(listed()).toEqual([
      `${prompt(1)} | Your answer: ${WORDS}`,
      `${prompt(2)} | Your own answer: ${WORDS}`,
    ]);
    await readCheck();
    await press("Enter");
    expect(posts()).toEqual([post(1, WORDS), post(2, WORDS, true)]);
    const shown = [...log().querySelectorAll(".question-outcome")].map((p) => p.textContent);
    expect(shown).toEqual([`Your answer: ${WORDS}`, `Your own answer: ${WORDS}`]);
  });

  it("leaves Up, Left and Right to the caret between lines", async () => {
    questions = [question(1), question(2)];
    await openChat();
    await press("4");
    type(WORDS);
    caret(WORDS.indexOf("second"));
    for (const key of ["ArrowUp", "ArrowLeft", "ArrowRight"]) {
      expect(await press(key)).toBe(true);
    }
    expect(label()).toBe(`Your own answer to: ${prompt(1)}`);
  });

  it("brings a failed message back with its lines, over a box of only new lines", async () => {
    let fail: (response: Response) => void = () => {};
    fetchMock.mockImplementation((url, init) =>
      String(url) === "/api/chat/messages"
        ? new Promise<Response>((resolve) => (fail = resolve))
        : Promise.resolve(backend(String(url), init)),
    );
    await openChat();
    type(WORDS);
    await ctrlEnter();
    type("\n");
    await act(async () => fail(json409("no_api_key")));
    await flush();
    expect(box()).toHaveValue(WORDS);
  });
});
