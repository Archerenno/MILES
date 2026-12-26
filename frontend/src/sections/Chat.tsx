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
  getChatStatus,
  getCurrentConversation,
  sendMessage,
  type BudgetStatus,
  type ChatMessage,
  type ChatStatus,
} from "../api/chat";
import ChatSpend from "./ChatSpend";
import { formatTime } from "./formatTime";
import { current } from "./questionSet";
import QuestionPanel from "./QuestionPanel";
import QuestionRow from "./QuestionRow";
import { useFocusAfterDialog } from "./useFocusAfterDialog";
import { useQuestionBox } from "./useQuestionBox";
import { useQuestions } from "./useQuestions";

const ADVISORY_DESCRIPTION = "Reasoned from your rules text, not checked by the rules engine.";

/** How much of the conversation's visible height Page Up and Page Down move. */
const PAGE_FRACTION = 0.9;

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

interface Outgoing {
  text: string;
  sentAt: string;
}

/** Text is only ever rendered as text: model output is never read as HTML or Markdown. */
function MessageRow({
  role,
  text,
  sentAt,
  message,
}: {
  role: ChatMessage["role"];
  text: string;
  sentAt: string;
  message?: ChatMessage;
}) {
  const descriptionId = useId();
  const headings = message?.context_headings ?? [];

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
      {headings.length > 0 && <p className="message-note">from: {headings.join(", ")}</p>}
      {message?.reply_status === "failed" && (
        <p className="message-note message-failure">MILES couldn't reply.</p>
      )}
    </li>
  );
}

export default function Chat() {
  const [load, setLoad] = useState<"loading" | "ready" | "error">("loading");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [outgoing, setOutgoing] = useState<Outgoing | null>(null);
  const [sendFailed, setSendFailed] = useState(false);
  /** A message that failed while the box was a question's: back when it is free. */
  const [unsent, setUnsent] = useState<string | null>(null);
  const [status, setStatus] = useState<ChatStatus | null>(null);
  const [statusFailed, setStatusFailed] = useState(false);
  const [budget, setBudget] = useState<BudgetStatus | null>(null);
  /** Read out by screen readers only: what became of the last send. */
  const [announcement, setAnnouncement] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const card = useRef<HTMLDivElement>(null);
  const choices = useRef<HTMLUListElement>(null);
  const review = useRef<HTMLOListElement>(null);
  const inputId = useId();
  const keyNoticeId = useId();

  const pending = outgoing !== null || messages.some((m) => m.reply_status === "pending");
  const keyNotice = status && status.ai !== "ready" ? KEY_NOTICES[status.ai] : undefined;
  const documentNotice =
    status && status.document !== "loaded" ? DOCUMENT_NOTICES[status.document] : undefined;

  const since = messages[0]?.created_at ?? null;
  const {
    state: questionsState,
    questions,
    answer,
    outcomeOf,
  } = useQuestions(since, (question) =>
    setAnnouncement(`MILES is waiting for your answer: ${question.prompt}`),
  );
  const box = useQuestionBox({
    questions,
    answer,
    outcomeOf,
    messaging: draft !== "",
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
  const blocked = keyNotice !== undefined && view === "message";

  // Oldest first. A message still being sent is the newest thing there is.
  const resolved = questions.filter((question) => question.status !== "pending");
  const items = [
    ...messages.map((message) => ({ at: message.created_at, message, question: undefined })),
    ...resolved.map((question) => ({ at: question.created_at, question, message: undefined })),
  ].sort((a, b) => Date.parse(a.at) - Date.parse(b.at));
  const shownQuestions = resolved.map((question) => question.id).join();

  useEffect(() => {
    input.current?.focus();
    const controller = new AbortController();
    const { signal } = controller;

    getCurrentConversation(signal).then(
      (conversation) => {
        if (!signal.aborted) {
          setMessages(conversation.messages);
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
          setBudget((current) => current ?? read.budget);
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

  // Stays at the newest message: on opening, and whenever something is added.
  useLayoutEffect(() => {
    if (log.current) {
      log.current.scrollTop = log.current.scrollHeight;
    }
  }, [messages, outgoing, shownQuestions, set.at]);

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

  // The focus follows what the keys act on, but is never taken from outside Chat.
  useLayoutEffect(() => {
    const active = document.activeElement;
    if (active && active !== document.body && !card.current?.contains(active)) {
      return;
    }
    focusView();
  }, [view, set.at]);

  useFocusAfterDialog(focusView);

  useEffect(() => {
    if (unsent !== null && view === "message") {
      setUnsent(null);
      setDraft((typed) => (typed === "" ? unsent : `${unsent}\n${typed}`));
    }
  }, [unsent, view]);

  function change(text: string) {
    if (view === "words") {
      dispatch({ type: "words", text });
    } else if (view === "gone") {
      dispatch({ type: "goneWords", words: text });
    } else {
      setDraft(text);
    }
  }

  /** Enter. Which of these it does is what the text box's label says. */
  async function send() {
    if (view === "words") {
      box.take();
      return;
    }
    if (view === "gone") {
      dispatch({ type: "error", text: "That question already has an outcome." });
      return;
    }
    const text = draft;
    if (load === "loading" || questionsState === "loading" || text.trim() === "") {
      return;
    }
    // Only messages need Claude: an answer is sent with no key.
    if (pending || keyNotice) {
      return;
    }
    setDraft("");
    dispatch({ type: "messageSent" });
    setSendFailed(false);
    setAnnouncement("");
    setOutgoing({ text, sentAt: new Date().toISOString() });
    try {
      const result = await sendMessage(text, crypto.randomUUID());
      const { owner_message, reply, failure_code } = result;
      setBudget(result.budget);
      const added = reply ? [owner_message, reply] : [owner_message];
      setMessages((current) => [
        ...current.filter((m) => !added.some((a) => a.id === m.id)),
        ...added,
      ]);
      setAnnouncement(failure_code ? "MILES couldn't reply." : "MILES has replied.");
    } catch {
      // Nothing typed is lost: it goes back in the box once that is free for a message.
      setUnsent((waiting) => (waiting === null ? text : `${waiting}\n${text}`));
      setSendFailed(true);
    }
    setOutgoing(null);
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
      dispatch({ type: draft === "" && set.left ? "return" : "leave" });
    } else if (view === "message") {
      if (!set.left || draft !== "" || set.at === null) {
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
    if (event.ctrlKey || event.altKey || event.metaKey || event.shiftKey) {
      return;
    }
    if (event.key === "Enter" && !event.nativeEvent.isComposing) {
      event.preventDefault();
      // A held Enter would go on to whatever the box turns into next.
      if (!event.repeat && (!box.sending || view === "message")) {
        void send();
      }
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
        {budget && <ChatSpend budget={budget} />}
      </div>
      <div ref={log} className="chat-log" role="region" aria-label="Conversation" tabIndex={0}>
        <ol className="messages">
          {items.map(({ message, question }) =>
            message ? (
              <MessageRow
                key={message.id}
                role={message.role}
                text={message.text}
                sentAt={message.created_at}
                message={message}
              />
            ) : (
              <QuestionRow key={`question-${question.id}`} question={question} />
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
    </div>
  );
}
