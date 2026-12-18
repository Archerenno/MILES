import { useEffect, useState } from "react";

import { ApiError } from "../api/client";
import { getHealth, type Health } from "../api/health";

type BackendStatus =
  | { kind: "loading" }
  | { kind: "connected"; health: Health }
  /** `status` is the HTTP status, or null when there was no usable answer. */
  | { kind: "error"; status: number | null };

export default function Home() {
  const [backend, setBackend] = useState<BackendStatus>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;

    getHealth(signal).then(
      (health) => {
        if (!signal.aborted) {
          setBackend({ kind: "connected", health });
        }
      },
      (error: unknown) => {
        if (!signal.aborted) {
          setBackend({ kind: "error", status: error instanceof ApiError ? error.status : null });
        }
      },
    );

    return () => controller.abort();
  }, []);

  return (
    <div className="card">
      <h1>Home</h1>
      {/* Stays mounted across the states, so that a screen reader hears each change. */}
      <div role="status" className="status">
        {backend.kind === "loading" && <p>Checking the backend…</p>}
        {backend.kind === "connected" && (
          <>
            <p className="status-line" data-state="connected">
              Connected
            </p>
            <dl className="status-details">
              <div>
                <dt>Name</dt>
                <dd>{backend.health.name}</dd>
              </div>
              <div>
                <dt>Version</dt>
                <dd>{backend.health.version}</dd>
              </div>
              <div>
                <dt>Database revision</dt>
                <dd>{backend.health.db_revision}</dd>
              </div>
            </dl>
          </>
        )}
        {backend.kind === "error" && (
          <>
            <p className="status-line" data-state="error">
              Can't reach the backend
            </p>
            <p>
              {backend.status === null
                ? "The request to /api/health got no answer."
                : `The request to /api/health failed with status ${backend.status}.`}
            </p>
          </>
        )}
      </div>
    </div>
  );
}
