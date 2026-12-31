import {
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from "react";

import {
  clearChat,
  getChatStatus,
  getCurrentConversation,
  getOlderMessages,
  retryMessage,
  sendMessage,
  type BudgetStatus,
  type ChatMessage,
  type ChatStatus,
  type Conversation,
  type SendResult,
} from "../api/chat";
import { ApiError } from "../api/client";
import { ClearDialog, clearProblem } from "../chat/ClearDialog";
import { clearSavedDesign, startDesign, useDesign } from "../chat/design";
import DesignSystem from "../chat/DesignSystem";
import { reasonFor } from "../chat/failures";
import ChatSources from "./ChatSources";
import ChatSpend from "./ChatSpend";
import { formatTime } from "./formatTime";
import { current, isBlank } from "./questionSet";
import QuestionPanel from "./QuestionPanel";
import QuestionRow from "./QuestionRow";
import { useFocusAfterDialog } from "./useFocusAfterDialog";
import { useQuestionBox } from "./useQuestionBox";
import { useQuestions } from "./useQuestions";
import { useStrayEnter } from "./useStrayEnter";

const ADVISORY_DESCRIPTION = "Reasoned from your rules text, not checked by the rules engine.";

/** How much of the conversation's visible height Page Up and Page Down move. */
const PAGE_FRACTION = 0.9;

/** How often a message still waiting for its reply is read again. */
export const PENDING_REREAD_MS = 3000;
const KEY_GUIDE = "docs/setup/claude-api-key.md";

/** Why nothing can be sent. Neither says anything about the key itself. */
const KEY_NOTICES: Record<Exclude<ChatStatus["ai"], "ready">, string> = {
  no_key:
    "MILES has no Claude key, so it can't send messages. Set MILES_ANTHROPIC_API_KEY, " +
    `then restart MILES. How to set it up: ${KEY_GUIDE}`,
  bad_key:
    "The Claude key looks wrong, so MILES can't send messages. Fix MILES_ANTHROPIC_API_KEY, " +
    `then restart MILES. How to set it up: ${KEY_GUIDE}`,
};

/** Said in words, never as a path. */
const DOCUMENT_PLACE = "active-system.md, in the systems folder of MILES's private folder";

/** Chat still works with each of these; MILES just answers without the rules. */
const DOCUMENT_NOTICES: Record<Exclude<ChatStatus["document"], "loaded">, string> = {
  missing: `MILES has no system document, so it answers without your rules. Put it in ${DOCUMENT_PLACE}.`,
  empty: `Your system document is empty, so MILES answers without your rules. Write them in ${DOCUMENT_PLACE}.`,
  unreadable:
    "MILES can't read your system document, so it answers without your rules. " +
    `Check that you can open ${DOCUMENT_PLACE}.`,
  too_large:
    "Your system document is too large, so MILES answers without your rules. " +
    `Shorten ${DOCUMENT_PLACE}.`,
  unsafe_location:
    "MILES's private folder is inside the repository where Git could publish it, so your " +
    "system document isn't read. Move the folder to one named private, or outside the " +
    `repository. The document goes in ${DOCUMENT_PLACE}.`,
};

/** Typed as the whole message, "/clear" clears the chat and is never sent to MILES. */
const isClearCommand = (text: string) => text.trim().toLowerCase() === "/clear";

/**
 * "/design" and a goal designs a system, and is never sent as a message. Returns the goal, empty
 * for "/design" alone, or null when the text is something else.
 */
function designGoal(text: string): string | null {
  const match = /^\/design(?:\s+([^]*))?$/i.exec(text.trim());
  return match && (match[1] ?? "");
}

interface Outgoing {
  text: string;
  sentAt: string;
}

/**
 * `incoming` added to `current`, each message once and oldest first. Its copy of a message wins.
 * Messages of another conversation replace what's there.
 */
function merge(current: ChatMessage[], incoming: ChatMessage[]): ChatMessage[] {
  const same = current[0]?.conversation_id === incoming[0]?.conversation_id;
  const byId = new Map((same ? current : []).map((m) => [m.id, m]));
  for (const message of incoming) {
    byId.set(message.id, message);
  }
  return [...byId.values()].sort((a, b) => a.id - b.id);
}

/** Where the next older page of a conversation ends. */
interface Older {
  conversationId: number | null;
  /** Null when there is none. */
  before: number | null;
}

const NO_OLDER: Older = { conversationId: null, before: null };

/**
 * The marker once messages of `conversationId` are shown. The same conversation keeps its own, so
 * what's loaded isn't asked for again; another one takes `before` in place of the stale one.
 */
function follow(current: Older, conversationId: number | null, before: number | null): Older {
  return conversationId === null || conversationId === current.conversationId
    ? current
    : { conversationId, before };
}

/** The newest page, along with the message `id` when that lies further back than the page does. */
async function readNewest(id?: number, signal?: AbortSignal): Promise<Conversation> {
  const newest = await getCurrentConversation(signal);
  const first = newest.messages[0];
  if (id === undefined || !first || id >= first.id) {
    return newest;
  }
  const page = await getOlderMessages(first.conversation_id, id + 1, signal);
  // Only that message: the rest of its page would move what's in view.
  const found = page.messages.filter((m) => m.id === id);
  return { ...newest, messages: [...found, ...newest.messages] };
}

/** Text is only ever rendered as text: model output is never read as HTML or Markdown. */
function MessageRow({
  role,
  text,
  sentAt,
  message,
  retrying = false,
  retryProblem,
  onRetry,
}: {
  role: ChatMessage["role"];
  text: string;
  sentAt: string;
  message?: ChatMessage;
  retrying?: boolean;
  /** Why the last "Try again" got nowhere, in place of the stored reason. */
  retryProblem?: string;
  onRetry?: (id: number) => void;
}) {
  const descriptionId = useId();
  const headings = message?.context_headings ?? [];
  const skipped = message?.skipped_files ?? [];

  return (
    <li className="message">
      <p className="message-meta">
        <span>{role === "owner" ? "you" : "miles"}</span>
        {message?.advisory && (
          <>
            <span className="message-advisory" aria-describedby={descriptionId}>
              advisory
            </span>
            <span id={descriptionId} className="visually-hidden">
              {ADVISORY_DESCRIPTION}
            </span>
          </>
        )}
        <time dateTime={sentAt}>{formatTime(sentAt)}</time>
      </p>
      <p className="message-text">{text}</p>
      {headings.length > 0 && <ChatSources headings={headings} />}
      {skipped.length > 0 && (
        <p className="message-note">
          {skipped.length} {skipped.length === 1 ? "file" : "files"} left out: {skipped.join(", ")}
        </p>
      )}
      {message?.reply_status === "failed" && !retrying && (
        <div className="message-failed">
          <p className="message-note message-failure">
            {retryProblem ??
              ["MILES couldn't reply.", reasonFor(message.failure_code)].filter(Boolean).join(" ")}
          </p>
          <button type="button" className="button" onClick={() => onRetry?.(message.id)}>
            Try again
          </button>
        </div>
      )}
    </li>
  );
}

export default function Chat() {
  const [load, setLoad] = useState<"loading" | "ready" | "error">("loading");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [outgoing, setOutgoing] = useState<Outgoing | null>(null);
  const [older, setOlder] = useState<Older>(NO_OLDER);
  const [olderFailed, setOlderFailed] = useState(false);
  /** The message whose "Try again" is in flight. */
  const [retrying, setRetrying] = useState<number | null>(null);
  const [retryProblem, setRetryProblem] = useState<{ id: number; text: string } | null>(null);
  const [confirming, setConfirming] = useState(false);
  /** Why the last command got nowhere. */
  const [commandProblem, setCommandProblem] = useState<string | null>(null);
  const clearing = useRef(false);
  const [sendFailed, setSendFailed] = useState(false);
  /** A message that failed while the box was a question's: back when it is free. */
  const [unsent, setUnsent] = useState<string | null>(null);
  const [status, setStatus] = useState<ChatStatus | null>(null);
  const [statusFailed, setStatusFailed] = useState(false);
  /** The month's spend, and when it was read. */
  const [spend, setSpend] = useState<{ budget: BudgetStatus; readAt: string } | null>(null);
  /** Read out by screen readers only: what became of the last send. */
  const [announcement, setAnnouncement] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const card = useRef<HTMLDivElement>(null);
  const choices = useRef<HTMLUListElement>(null);
  const review = useRef<HTMLOListElement>(null);
  const inputId = useId();
  const stray = useStrayEnter(input);
  /** Goes up on clear, so that a read begun before it is thrown away. */
  const epoch = useRef(0);
  const loadingOlder = useRef(false);
  /** The conversation on screen, so that an older page of a replaced one is thrown away. */
  const shown = useRef<number | undefined>(undefined);
  /** The distance from the bottom to hold while an older page is added above. */
  const fromBottom = useRef<number | null>(null);
  /** Whether the conversation is at its end, where it then stays as its room changes. */
  const atEnd = useRef(true);
  const lastTop = useRef(0);
  /** The first row in view before the resolved questions change, and where it was. */
  const inView = useRef<{ row: Element; top: number } | null>(null);
  const keyNoticeId = useId();

  const busy = outgoing !== null || retrying !== null;
  const pendingId = messages.find((m) => m.reply_status === "pending")?.id;
  const pending = busy || pendingId !== undefined;
  const newest = messages.at(-1);
  const retryingNewest = retrying !== null && retrying === newest?.id;
  const keyNotice = status && status.ai !== "ready" ? KEY_NOTICES[status.ai] : undefined;
  const documentNotice =
    status && status.document !== "loaded" ? DOCUMENT_NOTICES[status.document] : undefined;

  const since = messages[0]?.created_at ?? null;
  const {
    state: questionsState,
    questions,
    answer,
    outcomeOf,
  } = useQuestions(
    since,
    messages[0]?.conversation_id ?? null,
    (question) => setAnnouncement(`MILES is waiting for your answer: ${question.prompt}`),
    holdPlace,
  );
  const box = useQuestionBox({
    questions,
    answer,
    outcomeOf,
    messaging: !isBlank(draft),
    announce: setAnnouncement,
  });
  const { set, view, dispatch } = box;
  const entry = current(set);

  /** What the text box holds: the message, or the words for one question. */
  const value = view === "words" ? entry!.words : view === "gone" ? set.gone!.words : draft;
  /** Off while the choice or the check is made above it. */
  const boxOff = view === "choices" || view === "confirm";
  const label = {
    message: "Message to MILES",
    choices: "Choose an answer above",
    confirm: "Check your answers above",
    words: `${entry?.choices ? "Your own answer to" : "Answering"}: ${entry?.prompt}`,
    gone: `No longer waiting, so nothing is sent: ${set.gone?.prompt}`,
  }[view];
  const error = set.error && (set.gone || set.error.at === set.at) ? set.error.text : null;
  /** The key notice stops messages only: a question is still answered. */
  const blocked = keyNotice !== undefined && view === "message" && !isClearCommand(draft);

  const design = useDesign();

  // Oldest first. A message still being sent is the newest thing there is.
  const resolved = questions.filter((question) => question.status !== "pending");
  const items = [
    ...messages.map((message) => ({ at: message.created_at, message, question: undefined })),
    ...resolved.map((question) => ({ at: question.created_at, question, message: undefined })),
    // With neither, the item is the design.
    ...(design.at === null ? [] : [{ at: design.at, message: undefined, question: undefined }]),
  ].sort((a, b) => Date.parse(a.at) - Date.parse(b.at));
  const shownQuestions = resolved.map((question) => question.id).join();
  const last = items.at(-1);
  const lastRow =
    last &&
    (last.message ? `m${last.message.id}` : last.question ? `q${last.question.id}` : "design");

  function toEnd() {
    if (log.current) {
      log.current.scrollTop = log.current.scrollHeight;
      lastTop.current = log.current.scrollTop;
      atEnd.current = true;
    }
  }

  /** Called before a question's row comes or goes, so that what's in view can stay there. */
  function holdPlace() {
    const view = log.current;
    if (!view) {
      return;
    }
    const edge = view.getBoundingClientRect().top;
    const row = [...view.querySelectorAll(".message")].find(
      (item) => item.getBoundingClientRect().bottom > edge,
    );
    inView.current = row ? { row, top: row.getBoundingClientRect().top - edge } : null;
  }

  useEffect(() => {
    input.current?.focus();
    const controller = new AbortController();
    const { signal } = controller;

    getCurrentConversation(signal).then(
      (conversation) => {
        if (!signal.aborted) {
          setMessages(conversation.messages);
          setOlder({
            conversationId: conversation.conversation_id,
            before: conversation.older_before,
          });
          setLoad("ready");
        }
      },
      () => {
        if (!signal.aborted) {
          setLoad("error");
        }
      },
    );

    getChatStatus(signal).then(
      (read) => {
        if (!signal.aborted) {
          setStatus(read);
          // A send that answered first has the newer figure.
          const readAt = new Date().toISOString();
          setSpend((current) => current ?? { budget: read.budget, readAt });
        }
      },
      () => {
        if (!signal.aborted) {
          setStatusFailed(true);
        }
      },
    );

    return () => controller.abort();
  }, []);

  // Goes to the end: on opening, when the last row changes and when a message is being sent.
  useLayoutEffect(toEnd, [lastRow, newest?.reply_status, outgoing, retryingNewest]);

  // An older page goes in above, so what was in view stays where it was.
  useLayoutEffect(() => {
    shown.current = messages[0]?.conversation_id;
    if (log.current && fromBottom.current !== null) {
      log.current.scrollTop = log.current.scrollHeight - fromBottom.current;
      fromBottom.current = null;
    }
  }, [messages]);

  // Resolved questions come in among the messages, also above what's in view, and the panel
  // takes its height from the conversation. Neither moves what is being read.
  useLayoutEffect(() => {
    const held = inView.current;
    inView.current = null;
    if (atEnd.current) {
      toEnd();
    } else if (held?.row.isConnected && log.current) {
      const top = held.row.getBoundingClientRect().top - log.current.getBoundingClientRect().top;
      log.current.scrollTop += top - held.top;
    }
  }, [shownQuestions, set.at]);

  // The room also changes with the panel's lines, the status lines and the window.
  useEffect(() => {
    if (!log.current || typeof ResizeObserver === "undefined") {
      return;
    }
    const observer = new ResizeObserver(() => {
      if (atEnd.current) {
        toEnd();
      }
    });
    observer.observe(log.current);
    return () => observer.disconnect();
  }, []);

  // A reply can finish while this view has no request of its own waiting for it.
  useEffect(() => {
    if (pendingId === undefined) {
      return;
    }
    const controller = new AbortController();
    const { signal } = controller;
    const started = epoch.current;
    let timer: number | undefined;

    async function reread() {
      if (document.visibilityState !== "hidden") {
        try {
          const conversation = await readNewest(pendingId, signal);
          if (signal.aborted || started !== epoch.current) {
            return;
          }
          setMessages((current) =>
            conversation.messages.length ? merge(current, conversation.messages) : [],
          );
          setOlder((current) =>
            follow(current, conversation.conversation_id, conversation.older_before),
          );
          // Whatever a "Try again" was told is out of date now.
          setRetryProblem(null);
          const found = conversation.messages.find((m) => m.id === pendingId);
          if (found && found.reply_status !== "pending") {
            announce(found.failure_code);
          }
        } catch {
          // The next read tries again.
        }
      }
      if (!signal.aborted) {
        wait();
      }
    }

    function wait() {
      timer = window.setTimeout(() => void reread(), PENDING_REREAD_MS);
    }

    wait();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [pendingId]);

  function announce(failureCode: string | null) {
    setAnnouncement(failureCode ? "MILES couldn't reply." : "MILES has replied.");
  }

  function addResult({ owner_message, reply, failure_code, budget }: SendResult) {
    setSpend({ budget, readAt: new Date().toISOString() });
    // The result holds no older page marker, so another conversation starts without one.
    setOlder((current) => follow(current, owner_message.conversation_id, null));
    setMessages((current) => merge(current, reply ? [owner_message, reply] : [owner_message]));
    announce(failure_code);
  }

  /**
   * Reads the conversation again, as the server may hold more than what's shown. After a failed
   * first load, this takes that load's place.
   */
  async function catchUp(id?: number) {
    const started = epoch.current;
    try {
      const conversation = await readNewest(id);
      if (started !== epoch.current) {
        return;
      }
      if (load === "error") {
        // Earlier messages go in above, as an older page does.
        if (log.current) {
          fromBottom.current = log.current.scrollHeight - log.current.scrollTop;
        }
        setOlder({
          conversationId: conversation.conversation_id,
          before: conversation.older_before,
        });
        setLoad("ready");
      }
      setMessages((current) => merge(current, conversation.messages));
      setOlder((current) =>
        follow(current, conversation.conversation_id, conversation.older_before),
      );
    } catch {
      // What's shown stays.
    }
  }

  /** Puts the focus on what the keys act on now. */
  function focusView() {
    if (view === "choices") {
      // Focusing alone would scroll the panel to the list, and the question out of sight.
      choices.current?.focus({ preventScroll: true });
    } else if (view === "confirm") {
      review.current?.focus({ preventScroll: true });
    } else if (document.activeElement !== input.current) {
      input.current?.focus();
      input.current?.setSelectionRange(input.current.value.length, input.current.value.length);
    }
  }

  // The focus follows what the keys act on. It is never taken from outside Chat, from "Try
  // again" or "Clear chat", where Enter means something else, from a design or from an open dialog.
  useLayoutEffect(() => {
    const active = document.activeElement;
    const elsewhere =
      active &&
      active !== document.body &&
      (!card.current?.contains(active) ||
        active.matches(".chat-heading button, .chat-log button, .design, .design *"));
    if (elsewhere || document.querySelector("dialog[open]")) {
      return;
    }
    focusView();
  }, [view, set.at]);

  useFocusAfterDialog(focusView);

  /** From the design back to the box. `key` is what did it: still held, it isn't typing. */
  function leaveDesign(key: string | null) {
    box.chosenBy.current = key;
    focusView();
  }

  // Designing spends from the same budget, so the spend is read again after each paid step.
  const designSpending = design.busy === "asking" || design.busy === "drafting";
  const wasSpending = useRef(designSpending);

  useEffect(() => {
    if (wasSpending.current && !designSpending) {
      getChatStatus().then(
        (read) => setSpend({ budget: read.budget, readAt: new Date().toISOString() }),
        () => {},
      );
    }
    wasSpending.current = designSpending;
  }, [designSpending]);

  useEffect(() => {
    if (unsent !== null && view === "message") {
      setUnsent(null);
      setDraft((typed) => (isBlank(typed) ? unsent : `${unsent}\n${typed}`));
    }
  }, [unsent, view]);

  function change(text: string) {
    stray.acted();
    if (view === "words") {
      dispatch({ type: "words", text });
    } else if (view === "gone") {
      dispatch({ type: "goneWords", words: text });
    } else {
      setDraft(text);
      setCommandProblem(null);
    }
  }

  /** Ctrl+Enter, or the button. Which of these it does is what the text box's label says. */
  async function send() {
    if (view === "words") {
      if (!box.held()) {
        box.take();
      }
      return;
    }
    if (view === "gone") {
      dispatch({ type: "error", text: "That question already has an outcome." });
      return;
    }
    const text = draft;
    if (load === "loading" || questionsState === "loading" || isBlank(text) || clearing.current) {
      return;
    }
    if (isClearCommand(text)) {
      await clearByCommand();
      return;
    }
    // Messages and designs need Claude: an answer is sent with no key.
    if (keyNotice) {
      return;
    }
    const goal = designGoal(text);
    if (goal !== null) {
      const problem = startDesign(goal);
      setCommandProblem(problem);
      if (problem === null) {
        setDraft("");
      }
      return;
    }
    if (pending) {
      return;
    }
    setDraft("");
    dispatch({ type: "messageSent" });
    setSendFailed(false);
    setAnnouncement("");
    setOutgoing({ text, sentAt: new Date().toISOString() });
    try {
      addResult(await sendMessage(text, crypto.randomUUID()));
    } catch (error) {
      // Nothing typed is lost: it goes back in the box once that is free for a message.
      setUnsent((waiting) => (waiting === null ? text : `${waiting}\n${text}`));
      setSendFailed(true);
      // The message being answered may be one this view doesn't have.
      if (error instanceof ApiError && error.code === "reply_in_progress") {
        await catchUp();
      }
      setOutgoing(null);
      return;
    }
    setOutgoing(null);
    if (load === "error") {
      await catchUp();
    }
  }

  async function retry(id: number) {
    if (pending) {
      return;
    }
    // The button goes while the reply is awaited, so the focus moves to what the keys act on.
    // A second press of Enter must not reach a question that way, nor add a line to the box.
    box.hold();
    focusView();
    setRetrying(id);
    setRetryProblem(null);
    // A message that still waits for the box keeps its line.
    setSendFailed(unsent !== null);
    setAnnouncement("");
    try {
      addResult(await retryMessage(id));
    } catch (error) {
      const reason = error instanceof ApiError ? reasonFor(error.code) : undefined;
      setRetryProblem({ id, text: reason ?? "Couldn't try again." });
      setAnnouncement(reason ?? "Couldn't try again.");
      await catchUp(id);
    }
    setRetrying(null);
  }

  async function loadOlder() {
    const oldest = messages[0];
    if (!oldest || older.before === null || loadingOlder.current) {
      return;
    }
    loadingOlder.current = true;
    setOlderFailed(false);
    const started = epoch.current;
    try {
      const page = await getOlderMessages(oldest.conversation_id, older.before);
      if (started === epoch.current && shown.current === oldest.conversation_id) {
        // Empty when the conversation was deleted elsewhere: what's shown stays.
        if (page.messages.length) {
          if (log.current) {
            fromBottom.current = log.current.scrollHeight - log.current.scrollTop;
          }
          setMessages((current) => merge(current, page.messages));
        }
        setOlder({ conversationId: oldest.conversation_id, before: page.older_before });
      }
    } catch {
      if (started === epoch.current) {
        setOlderFailed(true);
      }
    }
    loadingOlder.current = false;
  }

  function onScroll() {
    const view = log.current;
    if (!view) {
      return;
    }
    // Only a move upwards leaves the end: less room for the conversation doesn't.
    if (view.scrollHeight - view.scrollTop - view.clientHeight <= 1) {
      atEnd.current = true;
    } else if (view.scrollTop < lastTop.current) {
      atEnd.current = false;
    }
    lastTop.current = view.scrollTop;
    if (view.scrollTop <= 0) {
      void loadOlder();
    }
  }

  function askToClear() {
    if (!busy) {
      setConfirming(true);
    }
  }

  /** Doesn't ask first: the command is typed out in full, and the messages stay saved. */
  async function clearByCommand() {
    if (busy) {
      setCommandProblem("MILES is still answering. Try again once it has.");
      return;
    }
    clearing.current = true;
    setCommandProblem(null);
    try {
      await clearChat();
      // Anything typed since stays.
      setDraft((typed) => (isClearCommand(typed) ? "" : typed));
      onCleared();
    } catch (error) {
      setCommandProblem(clearProblem(error));
    }
    clearing.current = false;
  }

  function onCleared() {
    epoch.current += 1;
    clearSavedDesign();
    setMessages([]);
    setOlder(NO_OLDER);
    setOlderFailed(false);
    setRetryProblem(null);
    setSendFailed(unsent !== null);
    setConfirming(false);
    setAnnouncement("");
    box.hold();
    focusView();
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    input.current?.focus();
    if (!box.sending || view === "message") {
      void send();
    }
  }

  /** Esc: leave the question for a message to MILES, or come back to it. */
  function escape(): boolean {
    if (box.sending && view !== "message") {
      return false;
    }
    if (questionsState === "loading") {
      // No question is known yet, so what Esc would switch away from isn't either.
      dispatch({ type: isBlank(draft) && set.left ? "return" : "leave" });
    } else if (view === "message") {
      if (!set.left || !isBlank(draft) || set.at === null) {
        return false;
      }
      dispatch({ type: "return" });
    } else {
      // Words in the box go along, to MILES.
      if (view === "words" || view === "gone") {
        setDraft(value);
      }
      dispatch({ type: "leave" });
    }
    return true;
  }

  /** The keys that work the same in the text box and in the panel above it. */
  function onSharedKey(event: KeyboardEvent<HTMLElement>) {
    if (event.key === "Escape" && !event.nativeEvent.isComposing) {
      if (escape()) {
        event.preventDefault();
      }
    } else if ((event.key === "PageUp" || event.key === "PageDown") && log.current) {
      event.preventDefault();
      const step = log.current.clientHeight * PAGE_FRACTION;
      log.current.scrollTop += event.key === "PageUp" ? -step : step;
      // Already at the top, nothing scrolls, so this asks again after a failed load.
      if (event.key === "PageUp") {
        onScroll();
      }
    }
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // A number held since it chose a choice isn't typing. A new press is.
    if (!event.repeat) {
      box.chosenBy.current = null;
    } else if (event.key === box.chosenBy.current) {
      event.preventDefault();
      return;
    }
    if (stray.isStray(event)) {
      event.preventDefault();
      return;
    }
    const { ctrlKey, altKey, metaKey, shiftKey } = event;
    // Enter alone, or with Shift, is left to the box: it starts a new line. Ctrl alone sends,
    // as AltGr arrives with Alt too.
    if (event.key === "Enter" && ctrlKey && !altKey && !metaKey && !shiftKey) {
      if (!event.nativeEvent.isComposing) {
        event.preventDefault();
        // A held key would go on to send whatever the box turns into next.
        if (!event.repeat && (!box.sending || view === "message")) {
          void send();
        }
      }
      return;
    }
    if (ctrlKey || altKey || metaKey || shiftKey) {
      return;
    }
    onSharedKey(event);
    if (view !== "words" || event.repeat || box.sending) {
      return;
    }
    // Arrows leave the box only when the caret can't move that way.
    const { selectionStart, selectionEnd, value: text } = event.currentTarget;
    const atStart = selectionStart === 0 && selectionEnd === 0;
    const atEnd = selectionStart === text.length && selectionEnd === text.length;
    if (event.key === "ArrowUp" && atStart && entry!.choices) {
      event.preventDefault();
      dispatch({ type: "highlight", index: entry!.highlight - 1 });
    } else if (set.several && event.key === "ArrowLeft" && atStart) {
      event.preventDefault();
      dispatch({ type: "step", by: -1 });
    } else if (set.several && event.key === "ArrowRight" && atEnd) {
      event.preventDefault();
      dispatch({ type: "step", by: 1 });
    }
  }

  return (
    <div ref={card} className="card chat">
      <div className="chat-heading">
        <h1>Chat</h1>
        {spend && <ChatSpend budget={spend.budget} readAt={spend.readAt} />}
        {newest && (
          <button type="button" className="button" onClick={askToClear}>
            Clear chat
          </button>
        )}
      </div>
      <div
        ref={log}
        className="chat-log"
        role="region"
        aria-label="Conversation"
        tabIndex={0}
        onScroll={onScroll}
      >
        <ol className="messages">
          {items.map(({ message, question }) =>
            message ? (
              <MessageRow
                key={message.id}
                role={message.role}
                text={message.text}
                sentAt={message.created_at}
                message={message}
                retrying={retrying === message.id}
                retryProblem={retryProblem?.id === message.id ? retryProblem.text : undefined}
                onRetry={(id) => void retry(id)}
              />
            ) : question ? (
              <QuestionRow key={`question-${question.id}`} question={question} />
            ) : (
              <DesignSystem
                key={`design-${design.shown}`}
                design={design}
                onLeave={leaveDesign}
              />
            ),
          )}
          {outgoing && <MessageRow role="owner" text={outgoing.text} sentAt={outgoing.sentAt} />}
        </ol>
      </div>
      {/* Stays mounted, so that a screen reader hears each change. */}
      <div role="status" className="chat-status">
        {load === "loading" && <p>Loading the conversation…</p>}
        {load === "error" && <p className="chat-error">Couldn't load the conversation.</p>}
        {statusFailed && <p className="chat-error">Couldn't check MILES's status.</p>}
        {keyNotice && (
          <p id={keyNoticeId} className="chat-notice">
            {keyNotice}
          </p>
        )}
        {documentNotice && <p className="chat-notice">{documentNotice}</p>}
        {pending && <p>MILES is thinking…</p>}
        {questionsState === "error" && <p className="chat-error">Couldn't load the questions.</p>}
        {set.notes.map((note, index) => (
          <p key={index} className="chat-notice">
            {note}
          </p>
        ))}
        {error && <p className="chat-error">{error}</p>}
        {sendFailed && (
          <p className="chat-error">
            Couldn't send the message.
            {unsent !== null && " It comes back when the box is free for a message: press Esc."}
          </p>
        )}
        {commandProblem && <p className="chat-error">{commandProblem}</p>}
        {olderFailed && <p className="chat-error">Couldn't load older messages.</p>}
        {announcement && <p className="visually-hidden">{announcement}</p>}
      </div>
      <QuestionPanel
        box={box}
        choicesRef={choices}
        reviewRef={review}
        onSharedKey={onSharedKey}
      />
      <form className="composer" onSubmit={submit}>
        <label htmlFor={inputId} className={view !== "message" ? "composer-answering" : undefined}>
          {label}
        </label>
        <div className="composer-row">
          <textarea
            ref={input}
            id={inputId}
            className="text-field"
            // One line while it is off, to leave the panel room.
            rows={boxOff ? 1 : 2}
            value={value}
            disabled={boxOff}
            // An answer on its way is for these words, so they stay as they are.
            readOnly={box.sending && view !== "message"}
            onChange={(event) => change(event.target.value)}
            onKeyDown={onKeyDown}
            onPointerDown={stray.acted}
            onBlur={stray.left}
            aria-describedby={blocked ? keyNoticeId : undefined}
          />
          <button
            type="submit"
            className="button button-main"
            disabled={blocked || boxOff}
            aria-describedby={blocked ? keyNoticeId : undefined}
          >
            {view === "words" && set.several ? "Next" : "Send"}
          </button>
        </div>
      </form>
      {confirming && newest && (
        <ClearDialog
          onCleared={onCleared}
          onClose={() => setConfirming(false)}
        />
      )}
    </div>
  );
}
