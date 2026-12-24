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

function formatTime(iso: string): string {
  return new Date(iso).toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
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
  const [status, setStatus] = useState<ChatStatus | null>(null);
  const [statusFailed, setStatusFailed] = useState(false);
  const [budget, setBudget] = useState<BudgetStatus | null>(null);
  /** Read out by screen readers only: what became of the last send. */
  const [announcement, setAnnouncement] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const inputId = useId();
  const keyNoticeId = useId();

  const pending = outgoing !== null || messages.some((m) => m.reply_status === "pending");
  const keyNotice = status && status.ai !== "ready" ? KEY_NOTICES[status.ai] : undefined;
  const documentNotice =
    status && status.document !== "loaded" ? DOCUMENT_NOTICES[status.document] : undefined;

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
  }, [messages, outgoing]);

  async function send() {
    const text = draft;
    if (load === "loading" || pending || keyNotice || text.trim() === "") {
      return;
    }
    setDraft("");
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
      // Nothing typed is lost: it goes back in the box, ahead of anything typed since.
      setDraft((current) => (current === "" ? text : `${text}\n${current}`));
      setSendFailed(true);
    }
    setOutgoing(null);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    input.current?.focus();
    void send();
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.ctrlKey || event.altKey || event.metaKey || event.shiftKey) {
      return;
    }
    if (event.key === "Enter" && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void send();
    } else if ((event.key === "PageUp" || event.key === "PageDown") && log.current) {
      event.preventDefault();
      const step = log.current.clientHeight * PAGE_FRACTION;
      log.current.scrollTop += event.key === "PageUp" ? -step : step;
    }
  }

  return (
    <div className="card chat">
      <div className="chat-heading">
        <h1>Chat</h1>
        {budget && <ChatSpend budget={budget} />}
      </div>
      <div ref={log} className="chat-log" role="region" aria-label="Conversation" tabIndex={0}>
        <ol className="messages">
          {messages.map((message) => (
            <MessageRow
              key={message.id}
              role={message.role}
              text={message.text}
              sentAt={message.created_at}
              message={message}
            />
          ))}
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
        {sendFailed && <p className="chat-error">Couldn't send the message.</p>}
        {announcement && <p className="visually-hidden">{announcement}</p>}
      </div>
      <form className="composer" onSubmit={submit}>
        <label htmlFor={inputId}>Message to MILES</label>
        <div className="composer-row">
          <textarea
            ref={input}
            id={inputId}
            className="text-field"
            rows={2}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={onKeyDown}
            aria-describedby={keyNotice ? keyNoticeId : undefined}
          />
          <button
            type="submit"
            className="button button-main"
            disabled={keyNotice !== undefined}
            aria-describedby={keyNotice ? keyNoticeId : undefined}
          >
            Send
          </button>
        </div>
      </form>
    </div>
  );
}
