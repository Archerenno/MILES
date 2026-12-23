import { useEffect, useState } from "react";
import { useSearchParams } from "react-router";

import { getEvents, getStatus, type CalendarEvents } from "../api/calendar";
import {
  addDays,
  dayHeading,
  formatDate,
  parseDate,
  splitByDay,
  weekHeading,
  weekOf,
  type DayEntry,
  type DayEvents,
} from "../calendar/dates";
import ErrorBoundary from "../shell/ErrorBoundary";

/** `shown` is the last answer that arrived, kept on screen while another loads or after it fails. */
interface Load {
  kind: "loading" | "loaded" | "failed";
  shown: CalendarEvents | null;
}

/** The week holding `date`, or holding the server's today when the URL names no date. */
async function loadWeek(date: string | null, signal: AbortSignal): Promise<CalendarEvents> {
  const day = parseDate(date ?? "") ?? parseDate((await getStatus(signal)).today);
  if (day === null) {
    throw new Error("The server sent no usable date");
  }
  const monday = weekOf(day)[0]!;
  return getEvents(formatDate(monday), formatDate(addDays(monday, 7)), signal);
}

function EventRow({ entry }: { entry: DayEntry }) {
  const { event, time, until } = entry;
  return (
    <li className="row calendar-event" data-shows-as={event.shows_as}>
      <span className="calendar-time">{time ?? (until ? `until ${until}` : "all day")}</span>
      <div>
        <p className="calendar-title">{event.title || "(no title)"}</p>
        <p className="calendar-marks">
          <span>{event.workspace}</span>
          {event.shows_as === "free" && <span>free</span>}
          {event.response === "tentative" && <span>tentative</span>}
          {event.response === "needs_action" && <span>not answered</span>}
        </p>
      </div>
    </li>
  );
}

function Day({ day, today }: { day: DayEvents; today: string }) {
  const isToday = formatDate(day.date) === today;
  // The week's heading has the year.
  const name = dayHeading(day.date).replace(/ \d+$/, "");
  const allDay = (entry: DayEntry) => entry.time === null && entry.until === null;
  const entries = [...day.entries.filter(allDay), ...day.entries.filter((e) => !allDay(e))];
  return (
    <section className="calendar-day" data-today={isToday || undefined}>
      <h2>{isToday ? `${name} · today` : name}</h2>
      {entries.length === 0 ? (
        <p>No events</p>
      ) : (
        <ul className="rows">
          {entries.map((entry) => (
            <EventRow key={entry.event.id} entry={entry} />
          ))}
        </ul>
      )}
    </section>
  );
}

function Week({ events }: { events: CalendarEvents }) {
  const monday = parseDate(events.start)!;
  return (
    <div className="calendar-week">
      {splitByDay(events.events, weekOf(monday)).map((day) => (
        <Day key={formatDate(day.date)} day={day} today={events.today} />
      ))}
    </div>
  );
}

function CalendarPage() {
  const [query] = useSearchParams();
  const date = query.get("date");
  const [load, setLoad] = useState<Load>({ kind: "loading", shown: null });

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    setLoad(({ shown }) => ({ kind: "loading", shown }));

    loadWeek(date, signal).then(
      (events) => {
        if (!signal.aborted) {
          setLoad({ kind: "loaded", shown: events });
        }
      },
      () => {
        if (!signal.aborted) {
          setLoad(({ shown }) => ({ kind: "failed", shown }));
        }
      },
    );

    return () => controller.abort();
  }, [date]);

  const { kind, shown } = load;
  const start = shown && parseDate(shown.start);

  return (
    <div className="card">
      <h1>{start ? weekHeading(start) : "Calendar"}</h1>
      {/* Stays mounted across the states, so that a screen reader hears each change. */}
      <div role="status">
        {kind === "loading" && !shown && <p>Loading the calendar…</p>}
        {kind === "failed" && (
          <p className="calendar-failed">
            {shown
              ? "Couldn't refresh the events. These are the last ones loaded."
              : "Couldn't load the calendar."}
          </p>
        )}
      </div>
      {shown && <Week events={shown} />}
    </div>
  );
}

export default function Calendar() {
  return (
    <ErrorBoundary>
      <CalendarPage />
    </ErrorBoundary>
  );
}
