import { NavLink, Outlet, useLocation } from "react-router";

import { Commands } from "../actions/Commands";
import type { Action } from "../actions/registry";
import { LapseLog } from "../activity/LapseLog";
import { ReasonPromptProvider } from "../activity/ReasonPrompt";
import { useRecordSectionOpens } from "../activity/sectionOpens";
import { FeedbackDialog } from "../feedback/FeedbackDialog";
import type { Section } from "../sections/registry";
import TimerReadout from "../timer/TimerReadout";
import ErrorBoundary from "./ErrorBoundary";

interface ShellProps {
  sections: readonly Section[];
  actions: readonly Action[];
}

export default function Shell({ sections, actions }: ShellProps) {
  useRecordSectionOpens(sections);
  const { pathname } = useLocation();

  return (
    <div className="shell">
      <header className="shell-header">
        <p className="wordmark">MILES</p>
        <nav className="shell-nav" aria-label="Sections">
          <ul>
            {sections
              .filter(({ unlisted }) => !unlisted)
              .map(({ id, label, path, routes }) => (
                <li key={id}>
                  {/* `end` only without sub-pages: then paths below match no route and must not mark it current. */}
                  <NavLink to={path} end={!routes?.length}>
                    {label}
                  </NavLink>
                </li>
              ))}
          </ul>
        </nav>
        <LapseLog />
      </header>
      <ReasonPromptProvider>
        <main className="shell-main">
          {/* Around the section only, so that the navigation keeps working. */}
          <ErrorBoundary resetKey={pathname}>
            <Outlet />
          </ErrorBoundary>
        </main>
      </ReasonPromptProvider>
      <FeedbackDialog sections={sections} />
      <Commands sections={sections} actions={actions} beside={<TimerReadout />} />
    </div>
  );
}
