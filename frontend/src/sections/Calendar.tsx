import { useRef, type KeyboardEvent, type MouseEvent } from "react";
import { Link, useSearchParams } from "react-router";

import { shouldIgnoreKey } from "../actions/shortcuts";
import {
  addDays,
  dayHeading,
  formatDate,
  nextDate,
  parseDate,
  previousDate,
  readLocalTime,
  readQuery,
  splitByDay,
  weekHeading,
  weekOf,
  type CalendarDate,
  type CalendarView,
  type DayEntry,
  type DayEvents,
} from "../calendar/dates";
import { NothingConnected, SourceLines } from "../calendar/Sources";
import { nothingConnected, partlyUncovered, windowWords } from "../calendar/status";
import { useCalendar, type Shown } from "../calendar/useCalendar";
import ErrorBoundary from "../shell/ErrorBoundary";

/** "Saturday 5 April". The page heading has the year. */
const shortDay = (date: CalendarDate) => dayHeading(date).replace(/ \d+$/, "");

function timeLabel({ time, until }: DayEntry): string {
  return time ?? (until ? `until ${until}` : "all day");
}

/** All-day events first, then the rest in the API's order. */
function ordered(entries: readonly DayEntry[]): DayEntry[] {
  const allDay = (entry: DayEntry) => entry.time === null && entry.until === null;
  return [...entries.filter(allDay), ...entries.filter((e) => !allDay(e))];
}

function Marks({ entry, calendar }: { entry: DayEntry; calendar?: string }) {
  const { event } = entry;
  return (
    <p className="calendar-marks">
      {calendar && <span>{calendar}</span>}
      <span>{event.workspace}</span>
      {event.shows_as === "free" && <span>free</span>}
      {event.response === "tentative" && <span>tentative</span>}
      {event.response === "needs_action" && <span>not answered</span>}
    </p>
  );
}

function EventRow({ entry }: { entry: DayEntry; day?: string }) {
  const { event } = entry;
  return (
    <li className="row calendar-event" data-shows-as={event.shows_as}>
      <span className="calendar-time">{timeLabel(entry)}</span>
      <div>
        <p className="calendar-title">{event.title || "(no title)"}</p>
        <Marks entry={entry} />
      </div>
    </li>
  );
}

/** The day view's row: the start and the end, and every detail in full. */
function DetailRow({ entry, day }: { entry: DayEntry; day?: string }) {
  const { event, time, until } = entry;
  const start = event.all_day ? null : readLocalTime(event.start);
  const end = event.all_day ? null : readLocalTime(event.end);
  let label = timeLabel(entry);
  if (end !== null && start !== null) {
    // An end at midnight belongs to the day before it, so on that day it needs no date.
    const lastDay = formatDate(end.time === "00:00" ? addDays(end.date, -1) : end.date);
    if (time !== null) {
      label = `${time} to ${end.time}`;
    }
    // `day` is the day shown: the start's on the first day, a later one after it.
    if (day !== undefined && lastDay > day) {
      label += ` on ${shortDay(end.date)}`;
    }
  }
  return (
    <li className="row calendar-event" data-shows-as={event.shows_as}>
      <span className="calendar-time">{label}</span>
      <div>
        <p className="calendar-title">{event.title || "(no title)"}</p>
        {until !== null && start !== null && (
          <p className="calendar-since">
            from {start.time} on {shortDay(start.date)}
          </p>
        )}
        {event.location && <p className="calendar-location">{event.location}</p>}
        <Marks entry={entry} calendar={event.calendar_name} />
      </div>
    </li>
  );
}

function EventList({
  entries,
  Row,
  day,
}: {
  entries: DayEntry[];
  Row: typeof EventRow;
  day?: string;
}) {
  if (entries.length === 0) {
    return <p>No events</p>;
  }
  return (
    <ul className="rows">
      {ordered(entries).map((entry) => (
        <Row key={entry.event.id} entry={entry} day={day} />
      ))}
    </ul>
  );
}

function WeekDay({
  day,
  today,
  onOpen,
}: {
  day: DayEvents;
  today: string;
  onOpen: (event: MouseEvent) => void;
}) {
  const date = formatDate(day.date);
  const isToday = date === today;
  const name = shortDay(day.date);
  return (
    <section className="calendar-day" data-today={isToday || undefined}>
      <h2>
        <Link to={{ search: `?view=day&date=${date}` }} onClick={onOpen}>
          {isToday ? `${name} · today` : name}
        </Link>
      </h2>
      <EventList entries={day.entries} Row={EventRow} />
    </section>
  );
}

function Days({ shown, onOpen }: { shown: Shown; onOpen: (event: MouseEvent) => void }) {
  const { view, events } = shown;
  const first = parseDate(events.start)!;
  if (view === "day") {
    const [day] = splitByDay(events.events, [first]);
    return (
      <section className="calendar-day-view" aria-label={dayHeading(first)}>
        {events.start === events.today && <p>today</p>}
        <EventList entries={day!.entries} Row={DetailRow} day={events.start} />
      </section>
    );
  }
  return (
    <div className="calendar-week">
      {/* Keyed by position, so a focused heading stays focused when the week changes. */}
      {splitByDay(events.events, weekOf(first)).map((day, index) => (
        <WeekDay key={index} day={day} today={events.today} onOpen={onOpen} />
      ))}
    </div>
  );
}

function rangeHeading({ view, events }: Shown): string {
  const first = parseDate(events.start);
  if (first === null) {
    return "Calendar";
  }
  return view === "day" ? dayHeading(first) : weekHeading(first);
}

type Action = "day" | "week" | "previous" | "today" | "next" | "refresh";

const CONTROLS: readonly { action: Action; label: string; key: string }[] = [
  { action: "day", label: "Day", key: "d" },
  { action: "week", label: "Week", key: "w" },
  { action: "previous", label: "Previous", key: "p" },
  { action: "today", label: "Today", key: "t" },
  { action: "next", label: "Next", key: "n" },
  { action: "refresh", label: "Refresh", key: "r" },
];

function CalendarPage() {
  const [query, setQuery] = useSearchParams();
  const { view, date } = readQuery(query);
  const dateText = date && formatDate(date);
  const { load, status, fetching, refreshFailed, result, reload, refresh } = useCalendar(
    view,
    dateText,
  );
  const buttons = useRef<Partial<Record<Action, HTMLButtonElement | null>>>({});

  const { kind, shown, changed } = load;

  /** A change of view removes the day headings, so focus on one moves to the view's button. */
  function keepFocus(next: CalendarView) {
    if (document.activeElement?.closest(".calendar-day h2")) {
      buttons.current[next]?.focus();
    }
  }

  function go(nextView: CalendarView, nextDay: CalendarDate | null) {
    const search: Record<string, string> = { view: nextView };
    if (nextDay !== null) {
      search.date = formatDate(nextDay);
    }
    if (nextView !== view) {
      keepFocus(nextView);
    }
    setQuery(search);
  }

  function act(action: Action) {
    if (action === "day" || action === "week") {
      go(action, date);
    } else if (action === "refresh") {
      refresh();
    } else if (action === "today") {
      // The address doesn't change without a date, so it has to be asked for again.
      if (date === null) {
        reload();
      }
      go(view, null);
    } else {
      const from = date ?? parseDate(shown?.events.today ?? "");
      if (from !== null) {
        go(view, (action === "previous" ? previousDate : nextDate)(view, from));
      }
    }
  }

  function onKeyDown(event: KeyboardEvent) {
    if (shouldIgnoreKey(event) || event.shiftKey) {
      return;
    }
    // Lower-cased for Caps Lock.
    const control = CONTROLS.find(({ key }) => key === event.key.toLowerCase());
    if (control) {
      event.preventDefault();
      act(control.action);
    }
  }

  /** A plain click or Enter on a heading; one with a modifier opens elsewhere and moves nothing. */
  function onOpen(event: MouseEvent) {
    if (!(event.ctrlKey || event.metaKey || event.shiftKey || event.altKey)) {
      keepFocus("day");
    }
  }

  const heading = shown ? rangeHeading(shown) : "Calendar";
  const unconnected = status !== null && nothingConnected(status);

  return (
    <div className="card" onKeyDown={onKeyDown}>
      <h1>{heading}</h1>
      <div className="calendar-controls">
        {CONTROLS.map(({ action, label, key }) => (
          <button
            key={action}
            ref={(element) => {
              buttons.current[action] = element;
            }}
            type="button"
            className={action === "refresh" ? "button button-main" : "button"}
            aria-pressed={action === "day" || action === "week" ? action === view : undefined}
            aria-keyshortcuts={key}
            onClick={() => act(action)}
          >
            {label}
            <span className="button-key" aria-hidden="true">
              {key}
            </span>
          </button>
        ))}
      </div>
      {/* Stays mounted across the states, so that a screen reader hears each change. */}
      <div role="status" className="calendar-status">
        {kind === "loading" && <p>{shown ? "Loading…" : "Loading the calendar…"}</p>}
        {kind !== "loading" && fetching && <p>Fetching…</p>}
        {!fetching && result && <p className="visually-hidden">{result}</p>}
        {refreshFailed && <p className="calendar-failed">Couldn't start a refresh.</p>}
        {kind === "loaded" && changed && <p className="visually-hidden">{heading}</p>}
        {kind === "failed" && (
          <p className="calendar-failed">
            {shown
              ? "Couldn't refresh the events. These are the last ones loaded."
              : "Couldn't load the calendar."}
          </p>
        )}
      </div>
      {status && !unconnected && <SourceLines status={status} />}
      {status &&
        !unconnected &&
        shown &&
        partlyUncovered(status, shown.events.start, shown.events.end) && (
          <p className="calendar-uncovered">{windowWords(status)}</p>
        )}
      {status && unconnected ? (
        <NothingConnected status={status} />
      ) : (
        shown && (
          <ErrorBoundary resetKey={shown}>
            <Days shown={shown} onOpen={onOpen} />
          </ErrorBoundary>
        )
      )}
    </div>
  );
}

export default function Calendar() {
  const [query] = useSearchParams();
  return (
    <ErrorBoundary resetKey={query.toString()}>
      <CalendarPage />
    </ErrorBoundary>
  );
}
