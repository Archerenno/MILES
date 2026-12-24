// Loading and reloading for the Hours section.

import { useEffect, useState } from "react";

import { getHours, type Hours } from "../api/hours";

export const RELOAD_MS = 60_000;

/** `hours` is the last answer that arrived, kept while another loads or after it fails. */
export interface HoursLoad {
  hours: Hours | null;
  failed: boolean;
}

const isVisible = () => document.visibilityState !== "hidden";

export function useHours(): HoursLoad {
  const [load, setLoad] = useState<HoursLoad>({ hours: null, failed: false });

  useEffect(() => {
    let controller: AbortController | undefined;
    let timer: ReturnType<typeof setInterval> | undefined;

    // A newer load drops the older one, so a slow old answer can't undo a newer one.
    function reload() {
      controller?.abort();
      controller = new AbortController();
      const { signal } = controller;
      getHours(signal).then(
        (hours) => {
          if (!signal.aborted) {
            setLoad({ hours, failed: false });
          }
        },
        () => {
          if (!signal.aborted) {
            setLoad((last) => ({ ...last, failed: true }));
          }
        },
      );
    }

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
      controller?.abort();
      clearInterval(timer);
      document.removeEventListener("visibilitychange", look);
      window.removeEventListener("focus", look);
    };
  }, []);

  return load;
}
