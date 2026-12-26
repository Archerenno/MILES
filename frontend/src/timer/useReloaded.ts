// Loading and reloading for the parts of the Hours section.

import { useCallback, useEffect, useState } from "react";

export const RELOAD_MS = 60_000;

/** `value` is the last answer that arrived, kept while another loads or after it fails. */
export interface Reloaded<T> {
  value: T | null;
  failed: boolean;
  /** Loads again now. */
  reload: () => void;
  /** Takes `value` as the newest answer, and drops a load still on its way. */
  replace: (value: T) => void;
}

const isVisible = () => document.visibilityState !== "hidden";

/**
 * Loads on mount, when the window is seen again and once a minute while it is visible.
 * `get` must be the same function on every render.
 */
export function useReloaded<T>(get: (signal: AbortSignal) => Promise<T>): Reloaded<T> {
  const [load, setLoad] = useState<{ value: T | null; failed: boolean }>({
    value: null,
    failed: false,
  });
  // The load on its way, so that a newer one or an answer from a write can drop it.
  const [current] = useState<{ controller?: AbortController }>(() => ({}));

  const reload = useCallback(() => {
    current.controller?.abort();
    current.controller = new AbortController();
    const { signal } = current.controller;
    get(signal).then(
      (value) => {
        if (!signal.aborted) {
          setLoad({ value, failed: false });
        }
      },
      () => {
        if (!signal.aborted) {
          setLoad((last) => ({ ...last, failed: true }));
        }
      },
    );
  }, [get, current]);

  const replace = useCallback(
    (value: T) => {
      current.controller?.abort();
      setLoad({ value, failed: false });
    },
    [current],
  );

  useEffect(() => {
    let timer: ReturnType<typeof setInterval> | undefined;

    // No requests while hidden.
    function schedule() {
      clearInterval(timer);
      timer = isVisible() ? setInterval(reload, RELOAD_MS) : undefined;
    }

    function look() {
      schedule();
      if (isVisible()) {
        reload();
      }
    }

    reload();
    schedule();
    document.addEventListener("visibilitychange", look);
    window.addEventListener("focus", look);
    return () => {
      current.controller?.abort();
      clearInterval(timer);
      document.removeEventListener("visibilitychange", look);
      window.removeEventListener("focus", look);
    };
  }, [reload, current]);

  return { ...load, reload, replace };
}
