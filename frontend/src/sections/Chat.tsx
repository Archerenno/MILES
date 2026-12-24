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
import type { Choice, Question } from "../api/questions";
import { formatTime } from "./formatTime";
import QuestionRow, { ChoiceLines } from "./QuestionRow";
import { useQuestions } from "./useQuestions";

const ADVISORY_DESCRIPTION = "Reasoned from your rules text, not checked by the rules engine.";

/** How much of the conversation's visible height Page Up and Page Down move. */
const PAGE_FRACTION = 0.9;

interface Outgoing {
  text: string;
  sentAt: string;
}

/** Where the text box's Enter goes: a waiting question's id, or MILES. */
type Target = number | "message";

/** What became of the last answer, shown until the next Enter or Esc. */
type Notice = { error: string; choices?: Choice[] } | null;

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
  /** A message that failed while the box held an answer: back once the box is empty. */
  const [unsent, setUnsent] = useState<string | null>(null);
  /** Read out by screen readers only: what became of the last send. */
  const [announcement, setAnnouncement] = useState("");
  /** Fixed once text is typed, so that nothing arriving redirects it. */
  const [held, setHeld] = useState<Target | null>(null);
  const heldRef = useRef(held);
  /** Set by Esc: the next message goes to MILES although a question waits. */
  const [left, setLeft] = useState(false);
  const [notice, setNotice] = useState<Notice>(null);
  const answering = useRef(false);
  const selectDraft = useRef(false);
  const input = useRef<HTMLTextAreaElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const inputId = useId();

  const pending = outgoing !== null || messages.some((m) => m.reply_status === "pending");

  const since = messages[0]?.created_at ?? null;
  const {
    state: questionsState,
    questions,
    answer,
  } = useQuestions(since, (question) =>
    setAnnouncement(`MILES is waiting for your answer: ${question.prompt}`),
  );
  const waiting = questions.filter((question) => question.status === "pending");
  const target: Target = held ?? (left ? "message" : (waiting[0]?.id ?? "message"));
  const answered = questions.find((question) => question.id === target);
  let label = "Message to MILES";
  if (answered?.status === "pending") {
    label = `Answering: ${answered.prompt}`;
  } else if (target !== "message") {
    label = `No longer waiting, so nothing is sent${answered ? `: ${answered.prompt}` : ""}`;
  }

  // Oldest first. A message still being sent is the newest thing there is.
  const items = [
    ...messages.map((message) => ({ at: message.created_at, message, question: undefined })),
    ...questions.map((question) => ({ at: question.created_at, question, message: undefined })),
  ].sort((a, b) => Date.parse(a.at) - Date.parse(b.at));
  const shownQuestions = questions.map((question) => question.id).join();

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
  }, [messages, outgoing, shownQuestions]);

  // After a mismatch the text is selected, so that typing replaces it.
  useEffect(() => {
    if (selectDraft.current) {
      selectDraft.current = false;
      input.current?.select();
    }
  }, [notice]);

  useEffect(() => {
    heldRef.current = held;
  }, [held]);

  // Text typed before the first read of the questions ended is aimed as it ends.
  useEffect(() => {
    if (questionsState !== "loading" && held === null && draft !== "") {
      setHeld(target);
    }
  }, [questionsState, held, draft, target]);

  useEffect(() => {
    if (unsent !== null && draft === "") {
      setUnsent(null);
      setHeld("message");
      setDraft(unsent);
    }
  }, [unsent, draft]);

  function change(text: string) {
    setDraft(text);
    if (text === "") {
      setHeld(null);
    } else if (held === null && questionsState !== "loading") {
      setHeld(target);
    }
  }

  /** Text left in the box stays aimed where it was, so another Enter sends nothing. */
  function refuse(select: boolean) {
    selectDraft.current = select;
    setNotice({ error: "That question already has an outcome." });
  }

  async function sendAnswer(question: Question) {
    const text = draft;
    // Whatever the outcome, text left in the box stays aimed at this question.
    setHeld(question.id);
    if (question.status !== "pending") {
      refuse(true);
      return;
    }
    if (answering.current) {
      return;
    }
    answering.current = true;
    setNotice(null);
    setAnnouncement("");
    const result = await answer(question.id, text);
    answering.current = false;
    if (result.kind === "answered") {
      // Anything typed meanwhile stays, still aimed at the question just answered.
      if (input.current?.value === text) {
        setDraft("");
        setHeld(null);
      }
      setAnnouncement("Answer saved.");
    } else if (result.kind === "mismatch") {
      selectDraft.current = true;
      setNotice({ error: "That isn't one of the choices.", choices: question.choices ?? [] });
    } else if (result.kind === "resolved") {
      refuse(input.current?.value === text);
    } else {
      setNotice({ error: result.detail ?? "Couldn't send the answer." });
    }
  }

  /** Enter. Which of the two it does is what the text box's label says. */
  async function send() {
    const text = draft;
    if (load === "loading" || questionsState === "loading" || text.trim() === "") {
      return;
    }
    if (target !== "message") {
      // A question that was deleted is gone from the list: nothing is sent.
      if (answered) {
        await sendAnswer(answered);
      } else {
        refuse(true);
      }
      return;
    }
    if (pending) {
      return;
    }
    setDraft("");
    setHeld(null);
    setLeft(false);
    setNotice(null);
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
      // Nothing typed is lost: it goes back in the box, ahead of anything typed since
      // for MILES. An answer being typed keeps the box to itself.
      if (typeof heldRef.current === "number") {
        setUnsent(text);
      } else {
        setHeld("message");
        setDraft((current) => (current === "" ? text : `${text}\n${current}`));
      }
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
    } else if (event.key === "Escape" && !event.nativeEvent.isComposing) {
      if (target !== "message") {
        event.preventDefault();
        setLeft(true);
        setHeld(draft === "" ? null : "message");
        setNotice(null);
      } else if (draft === "" && waiting.length > 0) {
        event.preventDefault();
        setLeft(false);
        setHeld(null);
      }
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
        {pending && <p>MILES is thinking…</p>}
        {questionsState === "error" && <p className="chat-error">Couldn't load the questions.</p>}
        {notice && (
          <div className="chat-notice">
            <p className="chat-error">{notice.error}</p>
            {notice.choices && <ChoiceLines choices={notice.choices} />}
          </div>
        )}
        {sendFailed && (
          <p className="chat-error">
            Couldn't send the message.
            {unsent !== null && " It comes back when the box is empty."}
          </p>
        )}
        {announcement && <p className="visually-hidden">{announcement}</p>}
      </div>
      <form className="composer" onSubmit={submit}>
        <label htmlFor={inputId} className={target !== "message" ? "composer-answering" : undefined}>
          {label}
        </label>
        <div className="composer-row">
          <textarea
            ref={input}
            id={inputId}
            className="text-field"
            rows={2}
            value={draft}
            onChange={(event) => change(event.target.value)}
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
