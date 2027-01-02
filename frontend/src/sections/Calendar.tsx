import { useEffect, useRef, type MouseEvent } from "react";
import { Link, useSearchParams } from "react-router";

import { CALENDAR_ACTION, CALENDAR_CONTROLS, type CalendarAction } from "../calendar/actions";
import {
  addDays,
  allDayBars,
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
  type Bar,
  type CalendarView,
  type DayEntry,
  type DayEvents,
} from "../calendar/dates";
import { NothingConnected, SourceLines } from "../calendar/Sources";
import { nothingConnected, partlyUncovered, windowWords } from "../calendar/status";
import { useCalendar, type Shown } from "../calendar/useCalendar";
import ErrorBoundary from "../shell/ErrorBoundary";
import { WEEKDAYS, weekday } from "../ui/dates";

/** "Saturday 5 April". The page heading has the year. */
const shortDay = (date: CalendarDate) => dayHeading(date).replace(/ \d+$/, "");

function timeLabel({ time, until }: DayEntry): string {
  return time ?? (until ? `until ${until}` : "all day");
}

const isAllDay = ({ time, until }: DayEntry) => time === null && until === null;

const titleOf = ({ event }: { event: DayEntry["event"] }) => event.title || "(no title)";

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

/** A timed event in the week. */
function EventBlock({ entry }: { entry: DayEntry; day?: string }) {
  return (
    <li className="calendar-block" data-shows-as={entry.event.shows_as}>
      <span className="calendar-time">{timeLabel(entry)}</span>
      <p className="calendar-title">{titleOf(entry)}</p>
      <Marks entry={entry} />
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
    <li className="calendar-block" data-shows-as={event.shows_as}>
      <span className="calendar-time">{label}</span>
      <p className="calendar-title">{titleOf(entry)}</p>
      {until !== null && start !== null && (
        <p className="calendar-since">
          from {start.time} on {shortDay(start.date)}
        </p>
      )}
      {event.location && <p className="calendar-location">{event.location}</p>}
      <Marks entry={entry} calendar={event.calendar_name} />
    </li>
  );
}

function EventList({
  entries,
  Row,
  day,
  className = "calendar-events",
}: {
  entries: DayEntry[];
  Row: typeof EventBlock;
  day?: string;
  className?: string;
}) {
  return (
    <ul className={className}>
      {entries.map((entry) => (
        <Row key={entry.event.id} entry={entry} day={day} />
      ))}
    </ul>
  );
}

/** The weekday over the day number, at the top of a day's box. */
function DayName({ date, today }: { date: CalendarDate; today: boolean }) {
  const name = WEEKDAYS[weekday(date)];
  return (
    <>
      <span className="calendar-weekday">{today ? `${name} · today` : name}</span>{" "}
      <span className="calendar-number">{date.day}</span>
    </>
  );
}

function WeekDay({
  day,
  column,
  today,
  onOpen,
}: {
  day: DayEvents;
  column: number;
  today: string;
  onOpen: (event: MouseEvent) => void;
}) {
  const date = formatDate(day.date);
  const isToday = date === today;
  const timed = day.entries.filter((entry) => !isAllDay(entry));
  return (
    <section
      className="calendar-day"
      data-today={isToday || undefined}
      style={{ gridColumn: column + 1 }}
    >
      <h2>
        <Link to={{ search: `?view=day&date=${date}` }} onClick={onOpen}>
          <DayName date={day.date} today={isToday} />
        </Link>
      </h2>
      <div className="calendar-day-body">
        {timed.length > 0 && <EventList entries={timed} Row={EventBlock} />}
        {/* A day under an all-day bar has events, though none in its own box. */}
        {day.entries.length === 0 && <p>No events</p>}
      </div>
    </section>
  );
}

/** The all-day events of the week, each across the days it covers. */
function AllDayStrip({ bars }: { bars: Bar[] }) {
  return (
    <ul className="calendar-all-day">
      {bars.map(({ event, first, last, lane }) => (
        <li
          key={event.id}
          className="calendar-bar"
          data-shows-as={event.shows_as}
          style={{ gridColumn: `${first + 1} / ${last + 2}`, gridRow: lane + 1 }}
        >
          <p>
            {titleOf({ event })}
            {event.response === "tentative" && <span>tentative</span>}
            {event.response === "needs_action" && <span>not answered</span>}
          </p>
        </li>
      ))}
    </ul>
  );
}

function Day({ shown }: { shown: Shown }) {
  const { events } = shown;
  const first = parseDate(events.start)!;
  const isToday = events.start === events.today;
  const [day] = splitByDay(events.events, [first]);
  const allDay = day!.entries.filter(isAllDay);
  const timed = day!.entries.filter((entry) => !isAllDay(entry));
  return (
    <section
      className="calendar-day-view"
      data-today={isToday || undefined}
      aria-label={dayHeading(first)}
    >
      <p className="calendar-day-name">
        <DayName date={first} today={isToday} />
      </p>
      {allDay.length > 0 && (
        <EventList
          entries={allDay}
          Row={DetailRow}
          day={events.start}
          className="calendar-events calendar-day-all-day"
        />
      )}
      <div className="calendar-day-body">
        {timed.length > 0 && <EventList entries={timed} Row={DetailRow} day={events.start} />}
        {day!.entries.length === 0 && <p>No events</p>}
      </div>
    </section>
  );
}

function Days({ shown, onOpen }: { shown: Shown; onOpen: (event: MouseEvent) => void }) {
  const { view, events } = shown;
  if (view === "day") {
    return <Day shown={shown} />;
  }
  const week = weekOf(parseDate(events.start)!);
  return (
    <div className="calendar-week">
      {/* Keyed by position, so a focused heading stays focused when the week changes. */}
      {splitByDay(events.events, week).map((day, index) => (
        <WeekDay key={index} day={day} column={index} today={events.today} onOpen={onOpen} />
      ))}
      <AllDayStrip bars={allDayBars(events.events, week)} />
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

function CalendarPage() {
  const [query, setQuery] = useSearchParams();
  const { view, date } = readQuery(query);
  const dateText = date && formatDate(date);
  const { load, status, fetching, refreshFailed, result, reload, refresh } = useCalendar(
    view,
    dateText,
  );
  const buttons = useRef<Partial<Record<CalendarAction, HTMLButtonElement | null>>>({});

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

  function act(action: CalendarAction) {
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

  // The keys are the registry's (`actions/registry.ts`), which asks through this event.
  // No dependency list: `act` always sees what is shown now.
  useEffect(() => {
    const onAction = (event: Event) => act((event as CustomEvent<CalendarAction>).detail);
    window.addEventListener(CALENDAR_ACTION, onAction);
    return () => window.removeEventListener(CALENDAR_ACTION, onAction);
  });

  /** A plain click or Enter on a heading; one with a modifier opens elsewhere and moves nothing. */
  function onOpen(event: MouseEvent) {
    if (!(event.ctrlKey || event.metaKey || event.shiftKey || event.altKey)) {
      keepFocus("day");
    }
  }

  const heading = shown ? rangeHeading(shown) : "Calendar";
  const unconnected = status !== null && nothingConnected(status);

  return (
    <div className="card calendar">
      <div className="calendar-header">
        <h1>{heading}</h1>
        <div className="calendar-controls">
          {CALENDAR_CONTROLS.map(({ action, label, key }) => (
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
      {status && !unconnected && <SourceLines status={status} />}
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
