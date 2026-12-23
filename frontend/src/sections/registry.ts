import type { ComponentType } from "react";

import Calendar from "./Calendar";
import Chat from "./Chat";
import Home from "./Home";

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
];
