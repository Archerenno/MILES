import { matchRoutes } from "react-router";

import type { Section } from "./registry";

/**
 * The section whose own page or sub-page is at `pathname`, or undefined where the not-found page
 * shows. Matches the same paths as the routes in `App`.
 */
export function sectionFor(sections: readonly Section[], pathname: string): Section | undefined {
  const routes = sections.flatMap((section) => {
    const subPaths = (section.routes ?? []).map((route) => `${section.path}/${route.path}`);
    return [section.path, ...subPaths].map((path) => ({ path, handle: section }));
  });
  return matchRoutes(routes, pathname)?.[0]?.route.handle;
}
