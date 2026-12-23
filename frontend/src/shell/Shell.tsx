import { NavLink, Outlet } from "react-router";

import { LapseLog } from "../activity/LapseLog";
import { ReasonPromptProvider } from "../activity/ReasonPrompt";
import { useRecordSectionOpens } from "../activity/sectionOpens";
import type { Section } from "../sections/registry";

interface ShellProps {
  sections: readonly Section[];
}

export default function Shell({ sections }: ShellProps) {
  useRecordSectionOpens(sections);

  return (
    <div className="shell">
      <header className="shell-header">
        <p className="wordmark">MILES</p>
        <nav className="shell-nav" aria-label="Sections">
          <ul>
            {sections.map(({ id, label, path, routes }) => (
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
          <Outlet />
        </main>
      </ReasonPromptProvider>
    </div>
  );
}
