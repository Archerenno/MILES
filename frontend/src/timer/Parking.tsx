// The card under the navigation for the tasks that are back today, the flow block and what parking
// just did. It also holds the park dialog. With nothing to show, there is no card.

import { useEffect, useState } from "react";

import type { ParkingStatus } from "../api/parking";
import ErrorBoundary from "../shell/ErrorBoundary";
import { duration, minutesAndSeconds } from "./format";
import { ParkDialog } from "./ParkDialog";
import { OPEN_PARK, PARKING_NOTICE } from "./parkingEvents";
import { useParking } from "./useParking";

interface Notice {
  text: string;
  attention: boolean;
}

function Card() {
  const { status, taskLeft, flowLeft, takeTurn, reload } = useParking();
  const [parking, setParking] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);
  /** The finished flow block whose message was closed. */
  const [closed, setClosed] = useState<number | null>(null);

  useEffect(() => {
    const open = () => {
      if (document.querySelector("dialog[open]") === null) {
        setNotice(null);
        setParking(true);
        reload();
      }
    };
    const told = (event: Event) => {
      const text = (event as CustomEvent<string | null>).detail;
      setNotice(text === null ? null : { text, attention: true });
    };
    window.addEventListener(OPEN_PARK, open);
    window.addEventListener(PARKING_NOTICE, told);
    return () => {
      window.removeEventListener(OPEN_PARK, open);
      window.removeEventListener(PARKING_NOTICE, told);
    };
  }, [reload]);

  function parked(answer: ParkingStatus, dropped: boolean) {
    takeTurn()(answer);
    setNotice({
      text: dropped
        ? "Dropped. It won't come back."
        : `Parked. Debt from parking: ${duration(answer.debt_seconds)}.`,
      attention: false,
    });
  }

  const [first, ...rest] = status?.waiting ?? [];
  const flow = status?.flow && status.flow.block_id !== closed ? status.flow : null;
  const over = flow !== null && flowLeft === 0;

  return (
    <>
      {(flow || first || notice) && (
        <section className="parking">
          {flow && !over && (
            <p className="parking-line">
              <span className="parking-label">flow block</span>
              <span className="parking-time">{minutesAndSeconds(flowLeft ?? 0)}</span>
              {!flow.counting && <span className="parking-muted">waiting for the timer</span>}
            </p>
          )}
          {over && (
            <p className="parking-line">
              <span className="parking-over">Flow block over. The timer keeps running.</span>
              <button
                type="button"
                className="button button-small"
                onClick={() => setClosed(flow.block_id)}
              >
                Close
              </button>
            </p>
          )}
          {first && (
            <p className="parking-line">
              <span className="parking-label">back today</span>
              <span className="parking-time">{minutesAndSeconds(taskLeft ?? 0)}</span>
              <span className="parking-task">{first.name}</span>
              {!status?.counting && <span className="parking-muted">waiting for the timer</span>}
            </p>
          )}
          {rest.length > 0 && (
            <ol className="parking-next">
              {rest.map((task) => (
                <li key={task.park_id}>
                  <span className="parking-label">then</span> {task.name}
                </li>
              ))}
            </ol>
          )}
          {notice && (
            <p className={notice.attention ? "parking-line dialog-error" : "parking-line"}>
              {notice.text}
            </p>
          )}
        </section>
      )}
      {parking && (
        <ParkDialog
          status={status}
          onParked={parked}
          onFailedLate={() => setNotice({ text: "The task wasn't parked.", attention: true })}
          onClose={() => setParking(false)}
        />
      )}
    </>
  );
}

export default function Parking() {
  return (
    <ErrorBoundary fallback={null}>
      <Card />
    </ErrorBoundary>
  );
}
