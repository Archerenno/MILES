import {
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from "react";

import { getCurrentConversation, sendMessage, type ChatMessage } from "../api/chat";

const ADVISORY_DESCRIPTION = "Reasoned from your rules text, not checked by the rules engine.";

/** How much of the conversation's visible height Page Up and Page Down move. */
const PAGE_FRACTION = 0.9;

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
  /** Read out by screen readers only: what became of the last send. */
  const [announcement, setAnnouncement] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const inputId = useId();

  const pending = outgoing !== null || messages.some((m) => m.reply_status === "pending");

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
    if (load === "loading" || pending || text.trim() === "") {
      return;
    }
    setDraft("");
    setSendFailed(false);
    setAnnouncement("");
    setOutgoing({ text, sentAt: new Date().toISOString() });
    try {
      const { owner_message, reply, failure_code } = await sendMessage(text, crypto.randomUUID());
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
      <h1>Chat</h1>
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
          />
          <button type="submit" className="button button-main">
            Send
          </button>
        </div>
      </form>
    </div>
  );
}
