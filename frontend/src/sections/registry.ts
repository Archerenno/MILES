import type { ComponentType } from "react";

import type { Shortcut } from "../actions/shortcuts";
import Hours from "../timer/Hours";
import Calendar from "./Calendar";
import Chat from "./Chat";
import Home from "./Home";
import PrimitivePage from "./systems/PrimitivePage";
import SystemPage from "./systems/SystemPage";
import SystemsList from "./systems/SystemsList";

export interface SectionRoute {
  /** Relative to the section's path, no leading slash, e.g. ":systemId". */
  path: string;
  component: ComponentType;
}

export interface Section {
  /**
   * Unique key. It's stored in the activity history, so never rename it or reuse it for another
   * section. Lowercase letters, digits and hyphens, at most 40 characters: the backend refuses
   * anything else, and the open goes unrecorded.
   */
  id: string;
  /** Text shown in the navigation. */
  label: string;
  /** Absolute client-side path, e.g. "/". */
  path: string;
  component: ComponentType;
  /** Opens the section from any screen. It shows on the section's "Go to" action. */
  shortcut?: Shortcut;
  /**
   * No link in the header and no "Go to" action. The section's pages still open by their
   * address.
   */
  unlinked?: boolean;
  /**
   * Pages below the section's path. With any, the section's link stays current on every path below
   * it. Not supported on a section at "/", whose link would then be current everywhere.
   */
  routes?: readonly SectionRoute[];
}

// The single source for the navigation and the routes: add a section by adding an entry.
export const sections: readonly Section[] = [
  { id: "home", label: "Home", path: "/", component: Home },
  { id: "chat", label: "Chat", path: "/chat", component: Chat },
  { id: "calendar", label: "Calendar", path: "/calendar", component: Calendar },
  { id: "hours", label: "Hours", path: "/hours", component: Hours, shortcut: { key: "h", alt: true } },
  {
    id: "systems",
    label: "Systems",
    path: "/systems",
    component: SystemsList,
    // Until there is a read-only view to link to (#41).
    unlinked: true,
    routes: [
      { path: ":systemId", component: SystemPage },
      { path: ":systemId/primitives/new/:kind", component: PrimitivePage },
      { path: ":systemId/primitives/:primitiveId", component: PrimitivePage },
    ],
  },
];
