import type { CalendarStatus, SourceStatus } from "../api/calendar";
import { needsAttention, SETUP_GUIDE, sourceLabel, sourceWords } from "./status";

function Line({ source, status, guide }: LineProps) {
  return (
    <li data-attention={needsAttention(source, status.pulling) || undefined}>
      {sourceLabel(source)} · {sourceWords(source, status)}
      {guide && source.state === "not_configured" && ` · see ${SETUP_GUIDE}`}
    </li>
  );
}

interface LineProps {
  source: SourceStatus;
  status: CalendarStatus;
  guide?: boolean;
}

/** One line for each source, in a panel of their own. */
export function SourceLines({ status }: { status: CalendarStatus }) {
  return (
    <ul className="calendar-sources calendar-sources-panel" aria-label="Calendar sources">
      {status.sources.map((source) => (
        <Line key={source.source} source={source} status={status} guide />
      ))}
    </ul>
  );
}

/** In place of the lists when there is no calendar to show. */
export function NothingConnected({ status }: { status: CalendarStatus }) {
  return (
    <section className="calendar-unconnected">
      <h2>No calendar is connected</h2>
      <ul className="calendar-sources">
        {status.sources.map((source) => (
          <Line key={source.source} source={source} status={status} />
        ))}
      </ul>
      <p>To connect one, follow {SETUP_GUIDE}, then restart MILES.</p>
    </section>
  );
}
