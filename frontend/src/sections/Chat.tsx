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
import type { Choice, Question } from "../api/questions";
import ChatSpend from "./ChatSpend";
import { formatTime } from "./formatTime";
import QuestionRow, { ChoiceLines } from "./QuestionRow";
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

/** Where the text box's Enter goes: a waiting question's id, or MILES. */
type Target = number | "message";

/**
 * What became of the last answer, kept until the next Enter or Esc. One that lists a
 * question's choices names it, and shows only while the box is aimed there.
 */
type Notice = { error: string; question?: number; choices?: Choice[] } | null;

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
  const [status, setStatus] = useState<ChatStatus | null>(null);
  const [statusFailed, setStatusFailed] = useState(false);
  const [budget, setBudget] = useState<BudgetStatus | null>(null);
  /** Read out by screen readers only: what became of the last send. */
  const [announcement, setAnnouncement] = useState("");
  /** Fixed once text is typed, so that nothing arriving redirects it. */
  const [held, setHeld] = useState<Target | null>(null);
  const heldRef = useRef(held);
  /** Set by Esc: the next message goes to MILES although a question waits. */
  const [left, setLeft] = useState(false);
  const [notice, setNotice] = useState<Notice>(null);
  /** The question "Other" was picked for: the box holds the owner's own answer to it. */
  const [own, setOwn] = useState<number | null>(null);
  const ownRef = useRef(own);
  /** Counts Esc, so that a late reply doesn't undo it. */
  const escapes = useRef(0);
  /** Counts changes to the box, so that a late reply leaves what was typed since. */
  const edits = useRef(0);
  const answering = useRef(false);
  const selectDraft = useRef(false);
  const input = useRef<HTMLTextAreaElement>(null);
  const log = useRef<HTMLDivElement>(null);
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
    isPending,
  } = useQuestions(since, (question) =>
    setAnnouncement(`MILES is waiting for your answer: ${question.prompt}`),
  );
  const waiting = questions.filter((question) => question.status === "pending");
  const target: Target = own ?? held ?? (left ? "message" : (waiting[0]?.id ?? "message"));
  const answered = questions.find((question) => question.id === target);
  let label = "Message to MILES";
  if (answered?.status === "pending") {
    label = `${own === null ? "Answering" : "Your own answer to"}: ${answered.prompt}`;
  } else if (target !== "message") {
    label = `No longer waiting, so nothing is sent${answered ? `: ${answered.prompt}` : ""}`;
  }
  // Never another question's choices: a number read from them would answer this one.
  const shownNotice = notice?.question === undefined || notice.question === target ? notice : null;
  /** The key notice stops messages only: Send still answers a question. */
  const blocked = keyNotice !== undefined && target === "message";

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

  useEffect(() => {
    ownRef.current = own;
  }, [own]);

  // Text typed before the first read of the questions ended is aimed as it ends.
  useEffect(() => {
    if (questionsState !== "loading" && held === null && draft !== "") {
      setHeld(target);
    }
  }, [questionsState, held, draft, target]);

  useEffect(() => {
    if (unsent !== null && draft === "" && own === null) {
      setUnsent(null);
      setHeld("message");
      setDraft(unsent);
    }
  }, [unsent, draft, own]);

  function change(text: string) {
    edits.current += 1;
    setDraft(text);
    if (text === "") {
      setHeld(null);
      // Emptying the box keeps "Other" picked only while its question still waits.
      if (answered?.status !== "pending") {
        setOwn(null);
      }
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
    const escapesBefore = escapes.current;
    const editsBefore = edits.current;
    // The same words typed again may be meant for another question, or for MILES.
    const untouched = () => edits.current === editsBefore && input.current?.value === text;
    const result = await answer(question.id, text, own === question.id);
    answering.current = false;
    if (result.kind === "answered") {
      // Anything typed meanwhile stays, still aimed at the question just answered.
      if (untouched()) {
        setDraft("");
        setHeld(null);
        setOwn(null);
      } else if (input.current?.value === "") {
        setOwn(null);
      }
      setAnnouncement("Answer saved.");
    } else if (result.kind === "needs_text") {
      // Not if Esc was pressed meanwhile, the box is now held for another question or for
      // MILES, or this question has stopped waiting.
      const free = heldRef.current === null || heldRef.current === question.id;
      if (escapes.current === escapesBefore && free && isPending(question.id)) {
        // What picked "Other" is not the answer. Anything typed since stays.
        if (untouched()) {
          setDraft("");
          setHeld(null);
        }
        setOwn(question.id);
        setAnnouncement("Other picked. Write your own answer.");
      }
    } else if (result.kind === "mismatch") {
      selectDraft.current = untouched();
      setNotice({
        error: "That isn't one of the choices.",
        question: question.id,
        choices: question.choices ?? [],
      });
    } else if (result.kind === "resolved") {
      refuse(untouched());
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
    // Only messages need Claude: an answer is sent with no key.
    if (pending || keyNotice) {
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
      // Nothing typed is lost: it goes back in the box, ahead of anything typed since
      // for MILES. An answer being typed keeps the box to itself.
      if (typeof heldRef.current === "number" || ownRef.current !== null) {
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
      escapes.current += 1;
      setOwn(null);
      if (questionsState === "loading" && draft === "") {
        // No question is known yet, so what Esc would switch away from isn't either.
        event.preventDefault();
        setLeft(!left);
      } else if (questionsState === "loading" || target !== "message") {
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
        {shownNotice && (
          <div className="chat-notice">
            <p className="chat-error">{shownNotice.error}</p>
            {shownNotice.choices && <ChoiceLines choices={shownNotice.choices} />}
          </div>
        )}
        {sendFailed && (
          <p className="chat-error">
            Couldn't send the message.
            {unsent !== null &&
              (own === null
                ? " It comes back when the box is empty."
                : " It comes back after your answer.")}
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
            aria-describedby={blocked ? keyNoticeId : undefined}
          />
          <button
            type="submit"
            className="button button-main"
            disabled={blocked}
            aria-describedby={blocked ? keyNoticeId : undefined}
          >
            Send
          </button>
        </div>
      </form>
    </div>
  );
}
