import { useCallback, useRef, useState } from "react";

export type StatusTone = "info" | "error";

export interface StatusContent {
  text: string;
  tone: StatusTone;
  /** Changes with every show(), so the same text shown twice is a new node. */
  id: number;
}

/** Render it always, also with no message: a screen reader only hears changes to a mounted region. */
export default function StatusMessage({ message }: { message: StatusContent | null }) {
  return (
    <div role="status" className="status-message">
      {message && (
        <p key={message.id} data-tone={message.tone}>
          {message.text}
        </p>
      )}
    </div>
  );
}

/** The current message of a screen. It stays until it is replaced or cleared. */
export function useStatusMessage() {
  const [message, setMessage] = useState<StatusContent | null>(null);
  const lastId = useRef(0);

  /** Returns the message's id, for dismiss(). */
  const show = useCallback((text: string, tone: StatusTone = "info") => {
    lastId.current += 1;
    const id = lastId.current;
    setMessage({ text, tone, id });
    return id;
  }, []);
  const clear = useCallback(() => setMessage(null), []);
  /** Clears the message with this id. One shown since then stays. */
  const dismiss = useCallback(
    (id: number) => setMessage((now) => (now?.id === id ? null : now)),
    [],
  );

  return { message, show, clear, dismiss };
}
