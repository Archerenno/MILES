// Loading, polling and refreshing for the Calendar section.

import { useCallback, useEffect, useRef, useState } from "react";

import {
  getEvents,
  getStatus,
  refresh as postRefresh,
  type CalendarEvents,
  type CalendarStatus,
} from "../api/calendar";
import { addDays, formatDate, parseDate, weekOf, type CalendarView } from "./dates";
import { pullResult } from "./status";

export const POLL_MS = 2_000;
export const RELOAD_MS = 5 * 60_000;

export interface Shown {
  view: CalendarView;
  events: CalendarEvents;
}

/** `shown` is the last answer that arrived, kept on screen while another loads or after it fails. */
export interface Load {
  kind: "loading" | "loaded" | "failed";
  shown: Shown | null;
  /** True once a later range has replaced the first, which is what gets announced. */
  changed: boolean;
}

/**
 * The day or week holding `date`, or holding the server's today when the URL names no date. The
 * status is asked for with it, and has arrived by the time the events are returned.
 */
async function loadRange(
  view: CalendarView,
  date: string | null,
  signal: AbortSignal,
  apply: (status: CalendarStatus) => void,
): Promise<CalendarEvents> {
  const status = async () => {
    const answer = await getStatus(signal);
    if (!signal.aborted) {
      apply(answer);
    }
    return answer;
  };
  const events = (today: string) => {
    const day = parseDate(today);
    if (day === null) {
      throw new Error("The server sent no usable date");
    }
    const first = view === "day" ? day : weekOf(day)[0]!;
    const end = addDays(first, view === "day" ? 1 : 7);
    return getEvents(formatDate(first), formatDate(end), signal);
  };
  if (date === null) {
    return events((await status()).today);
  }
  const [answer] = await Promise.all([events(date), status()]);
  return answer;
}

const isVisible = () => document.visibilityState !== "hidden";

export function useCalendar(view: CalendarView, dateText: string | null) {
  const [load, setLoad] = useState<Load>({ kind: "loading", shown: null, changed: false });
  const [status, setStatus] = useState<CalendarStatus | null>(null);
  const [visible, setVisible] = useState(isVisible);
  const [reloads, setReloads] = useState(0);
  const [asking, setAsking] = useState(false);
  const [refreshFailed, setRefreshFailed] = useState(false);
  const [result, setResult] = useState<string | null>(null);

  const reload = useCallback(() => setReloads((count) => count + 1), []);

  // Answers are applied in the order they were asked for, so a slow old one can't undo a newer one.
  const turns = useRef({ taken: 0, applied: 0 });
  const takeTurn = useCallback(() => {
    const turn = ++turns.current.taken;
    return (next: CalendarStatus) => {
      if (turn > turns.current.applied) {
        turns.current.applied = turn;
        setStatus(next);
      }
    };
  }, []);

  const range = `${view} ${dateText}`;
  const loadedRange = useRef(range);
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    // Another load of the same range is quiet: the message, if any, stays until it answers.
    if (loadedRange.current !== range) {
      loadedRange.current = range;
      setLoad((last) => ({ ...last, kind: "loading" }));
      setRefreshFailed(false);
      setResult(null);
    }

    loadRange(view, dateText, signal, takeTurn()).then(
      (events) => {
        if (!signal.aborted) {
          setLoad((last) => ({
            kind: "loaded",
            shown: { view, events },
            changed:
              last.changed ||
              (last.shown !== null &&
                (last.shown.view !== view || last.shown.events.start !== events.start)),
          }));
        }
      },
      () => {
        if (!signal.aborted) {
          setLoad((last) => ({ ...last, kind: "failed" }));
        }
      },
    );

    return () => controller.abort();
  }, [view, dateText, range, reloads, takeTurn]);

  // Coming back to the window or tab loads again.
  useEffect(() => {
    const look = () => {
      setVisible(isVisible());
      if (isVisible()) {
        reload();
      }
    };
    document.addEventListener("visibilitychange", look);
    window.addEventListener("focus", look);
    return () => {
      document.removeEventListener("visibilitychange", look);
      window.removeEventListener("focus", look);
    };
  }, [reload]);

  useEffect(() => {
    if (!visible) {
      return;
    }
    const timer = setInterval(reload, RELOAD_MS);
    return () => clearInterval(timer);
  }, [visible, reload]);

  const pulling = status?.pulling ?? false;
  const busy = pulling || (status?.sources.some((s) => s.state === "signing_in") ?? false);

  useEffect(() => {
    if (!busy || !visible) {
      return;
    }
    const controller = new AbortController();
    const { signal } = controller;
    let timer: ReturnType<typeof setTimeout>;
    // One at a time: the next is timed from the last answer, or failure.
    const wait = () => {
      timer = setTimeout(async () => {
        const apply = takeTurn();
        try {
          const answer = await getStatus(signal);
          if (!signal.aborted) {
            apply(answer);
          }
        } catch {
          // The next poll tries again.
        }
        if (!signal.aborted) {
          wait();
        }
      }, POLL_MS);
    };
    wait();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [busy, visible, takeTurn]);

  // The events again once the pull or sign-in has ended.
  const wasBusy = useRef(false);
  useEffect(() => {
    if (wasBusy.current && !busy) {
      reload();
    }
    wasBusy.current = busy;
  }, [busy, reload]);

  const wasPulling = useRef(false);
  useEffect(() => {
    if (status === null) {
      return;
    }
    if (status.pulling) {
      setResult(null);
    } else if (wasPulling.current) {
      setResult(pullResult(status));
    }
    wasPulling.current = status.pulling;
  }, [status]);

  const inFlight = useRef(false);
  function refresh() {
    if (inFlight.current || pulling) {
      return;
    }
    inFlight.current = true;
    setAsking(true);
    setRefreshFailed(false);
    setResult(null);
    const apply = takeTurn();
    postRefresh()
      .then((answer) => {
        // So that its end is announced, even if it has ended already.
        wasPulling.current = true;
        apply(answer);
        if (!answer.pulling) {
          reload();
        }
      })
      .catch(() => setRefreshFailed(true))
      .finally(() => {
        inFlight.current = false;
        setAsking(false);
      });
  }

  return {
    load,
    status,
    fetching: asking || pulling,
    refreshFailed,
    result,
    reload,
    refresh,
  };
}
