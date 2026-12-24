import { useCallback, useLayoutEffect, useRef } from "react";

interface WriteQueueListeners {
  /** The last queued write succeeded. The moment to reload. */
  onEmpty: () => void;
  /**
   * A write rejected, with an ApiError or e.g. fetch's own error. The writes still queued were
   * dropped and `onEmpty` doesn't follow, so reload from the server here.
   */
  onFailure: (error: unknown) => void;
}

export type Write = () => Promise<unknown>;

/**
 * Sends a view's writes one at a time, in the order they were queued. Returns `enqueue`.
 * Writes queued before the view unmounts are still sent, but no listener is called after it.
 */
export function useWriteQueue(listeners: WriteQueueListeners): (write: Write) => void {
  const latest = useRef(listeners);
  const mounted = useRef(true);
  const waiting = useRef<Write[]>([]);
  const sending = useRef(false);

  useLayoutEffect(() => {
    latest.current = listeners;
  });
  useLayoutEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  return useCallback((write: Write) => {
    waiting.current.push(write);
    if (sending.current) {
      return;
    }
    sending.current = true;

    async function send() {
      for (let next = waiting.current.shift(); next; next = waiting.current.shift()) {
        try {
          await next();
        } catch (error) {
          waiting.current = [];
          // Before the listener, so that a write it queues is sent.
          sending.current = false;
          if (mounted.current) {
            latest.current.onFailure(error);
          }
          return;
        }
      }
      sending.current = false;
      if (mounted.current) {
        latest.current.onEmpty();
      }
    }

    void send();
  }, []);
}
