import type { ComponentType } from "react";

import Home from "./Home";

export interface Section {
  /** Stable, unique key. */
  id: string;
  /** Text shown in the navigation. */
  label: string;
  /** Absolute client-side path, e.g. "/". */
  path: string;
  component: ComponentType;
}

// The single source for the navigation and the routes: add a section by adding an entry.
export const sections: readonly Section[] = [
  { id: "home", label: "Home", path: "/", component: Home },
];
