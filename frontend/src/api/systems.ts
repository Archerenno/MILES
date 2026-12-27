// Hand-written from `miles.systems.models` and `miles.api.systems`. `systems.test.ts` checks
// `System` against `systems.examples.json`, which a backend test checks against the real schema.

import { apiFetch, apiWrite } from "./client";

/** A system, or a sub-system when `parent_id` is set. */
export interface System {
  id: number;
  uid: string;
  parent_id: number | null;
  name: string;
  description: string;
  /** The system's own archive time. A parent's isn't copied to it. */
  archived_at: string | null;
  /** Sent back as `expected_version` with a change. */
  version: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface SystemsAnswer {
  /** Every level, flat, oldest first. */
  systems: System[];
}

export interface SystemAnswer {
  system: System;
  sub_systems: System[];
  /** Oldest first. Not typed here, because no page shows them yet. */
  primitives: unknown[];
}

export interface ActiveSystemAnswer {
  system_id: number | null;
}

export interface NewSystem {
  name: string;
  description?: string;
  parent_id?: number;
}

export interface SystemChange {
  expected_version: number;
  name: string;
  description: string;
}

const query = (includeArchived: boolean) => (includeArchived ? "?include_archived=true" : "");

export function listSystems(
  includeArchived: boolean,
  signal?: AbortSignal,
): Promise<SystemsAnswer> {
  return apiFetch(`/systems${query(includeArchived)}`, { signal });
}

export function createSystem(system: NewSystem): Promise<System> {
  return apiWrite("POST", "/systems", system);
}

export function getSystem(
  id: number,
  includeArchived = false,
  signal?: AbortSignal,
): Promise<SystemAnswer> {
  return apiFetch(`/systems/${id}${query(includeArchived)}`, { signal });
}

export function updateSystem(id: number, change: SystemChange): Promise<System> {
  return apiWrite("PUT", `/systems/${id}`, change);
}

export function archiveSystem(id: number, expectedVersion: number): Promise<System> {
  return apiWrite("POST", `/systems/${id}/archive`, { expected_version: expectedVersion });
}

export function unarchiveSystem(id: number, expectedVersion: number): Promise<System> {
  return apiWrite("POST", `/systems/${id}/unarchive`, { expected_version: expectedVersion });
}

export function getActiveSystem(signal?: AbortSignal): Promise<ActiveSystemAnswer> {
  return apiFetch("/active-system", { signal });
}

/** `null` clears the active time system. */
export function setActiveSystem(systemId: number | null): Promise<ActiveSystemAnswer> {
  return apiWrite("PUT", "/active-system", { system_id: systemId });
}
