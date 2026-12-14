import { NavLink, Outlet } from "react-router";

import type { Section } from "../sections/registry";

interface ShellProps {
  sections: readonly Section[];
}

export default function Shell({ sections }: ShellProps) {
  return (
    <div className="shell">
      <header className="shell-header">
        <p className="wordmark">MILES</p>
        <nav className="shell-nav" aria-label="Sections">
          <ul>
            {sections.map(({ id, label, path }) => (
              <li key={id}>
                {/* `end`: paths below a section match no route, so they must not mark it current. */}
                <NavLink to={path} end>
                  {label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
      </header>
      <main className="shell-main">
        <Outlet />
      </main>
    </div>
  );
}
