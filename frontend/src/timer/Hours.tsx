import { useEffect } from "react";

import { LAPSE_LOGGED } from "../activity/openLapseLog";
import { getHours } from "../api/hours";
import ErrorBoundary from "../shell/ErrorBoundary";
import { ChecklistEditor } from "./ChecklistEditor";
import { DaysOff } from "./DaysOff";
import { useReloaded } from "./useReloaded";

/** "3h 05m". Rounded down, so it never claims time that wasn't worked. */
export function formatHours(seconds: number): string {
  const minutes = Math.floor(seconds / 60);
  return `${Math.floor(minutes / 60)}h ${String(minutes % 60).padStart(2, "0")}m`;
}

function Tile({ label, seconds }: { label: string; seconds: number | null }) {
  return (
    <section className="card tile" aria-label={label}>
      <h2 className="tile-label">{label}</h2>
      <p className="tile-number">{seconds === null ? "–" : formatHours(seconds)}</p>
    </section>
  );
}

function HoursPage() {
  const { value: hours, failed, reload } = useReloaded(getHours);
  // A lapse moves time from on task to off task.
  useEffect(() => {
    window.addEventListener(LAPSE_LOGGED, reload);
    return () => window.removeEventListener(LAPSE_LOGGED, reload);
  }, [reload]);

  return (
    <div className="hours">
      <h1>Hours</h1>
      {failed && (
        <p className="hours-note" role="status">
          {hours ? "Couldn't refresh. These numbers may be out of date." : "Couldn't load hours."}
        </p>
      )}
      {!hours && !failed && <p className="hours-note">Loading…</p>}
      {hours && (
        <>
          {hours.flagged && (
            <p className="hours-flagged" role="status">
              A run is flagged. It is left out of these totals until it is fixed.
            </p>
          )}
          <div className="tiles">
            <Tile label="Today" seconds={hours.today_seconds} />
            <Tile label="This week" seconds={hours.week_seconds} />
            <Tile label="Average per working day" seconds={hours.average_seconds} />
            <Tile label="Off task today" seconds={hours.off_task_today_seconds} />
          </div>
        </>
      )}
      {/* A change of days off changes the average. */}
      <DaysOff onChange={reload} />
      <ChecklistEditor />
    </div>
  );
}

export default function Hours() {
  return (
    <ErrorBoundary>
      <HoursPage />
    </ErrorBoundary>
  );
}
