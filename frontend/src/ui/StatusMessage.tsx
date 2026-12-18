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

  const show = useCallback((text: string, tone: StatusTone = "info") => {
    lastId.current += 1;
    setMessage({ text, tone, id: lastId.current });
  }, []);
  const clear = useCallback(() => setMessage(null), []);

  return { message, show, clear };
}
