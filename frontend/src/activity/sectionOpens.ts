import { useEffect, useRef } from "react";
import { useLocation } from "react-router";

import { apiWrite } from "../api/client";
import type { Section } from "../sections/registry";
import { sectionFor } from "../sections/sectionFor";

export const SECTION_OPEN_TIMEOUT_MS = 5000;

interface SectionOpened {
  id: number;
}

/** Fire and forget: a failure is dropped, with no console output and no effect on the UI. */
function postSectionOpen(section: string): void {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), SECTION_OPEN_TIMEOUT_MS);
  void apiWrite<SectionOpened>(
    "POST",
    "/activity/section-opens",
    { section },
    { signal: controller.signal },
  )
    .catch(() => {})
    .finally(() => clearTimeout(timer));
}

/**
 * Records a section open whenever the section shown differs from the last one recorded. Call it
 * once, from a component that stays mounted while sections change.
 */
export function useRecordSectionOpens(sections: readonly Section[]): void {
  const { pathname } = useLocation();
  const current = sectionFor(sections, pathname)?.id;
  // A ref, so that StrictMode's second run of the effect doesn't post again.
  const recorded = useRef<string | undefined>(undefined);

  useEffect(() => {
    if (current !== undefined && current !== recorded.current) {
      recorded.current = current;
      postSectionOpen(current);
    }
  }, [current]);
}
