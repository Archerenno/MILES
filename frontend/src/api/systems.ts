// Hand-written from `miles.systems` and `miles.api.systems`. `systems.test.ts` checks the
// types against `systems.examples.json`, which a backend test checks against the real schema.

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
  /** Oldest first. */
  primitives: Primitive[];
}

export interface RotationItem {
  id: string;
  label: string;
  available: boolean;
}

export interface RotationDefinition {
  kind: "rotation";
  schema_version: 1;
  items: RotationItem[];
}

export interface RotationState {
  cursor_item_id: string | null;
}

/** A rotation's `derived`. */
export interface RotationDerived {
  /** The first available item from the cursor on. Null when there is none. */
  next_item_id: string | null;
}

export interface AdvanceAnswer {
  primitive: Primitive;
  result: { done_item_id: string; cursor_moved: boolean; wrapped: boolean };
}

export interface SkipAnswer {
  primitive: Primitive;
  result: { skipped_item_id: string; wrapped: boolean };
}

/** Every kind's definition, told apart by `kind`. A new kind is a new member. */
export type Definition = RotationDefinition;

export type Kind = Definition["kind"];

export interface Primitive {
  id: number;
  uid: string;
  system_id: number;
  kind: Kind;
  name: string;
  notes: string;
  definition: Definition;
  /** By kind, e.g. `RotationState`. `{}` for a kind without state. */
  state: Record<string, unknown>;
  derived: Record<string, unknown>;
  /** Sent back as `expected_definition_version` with a change. */
  definition_version: number;
  state_version: number;
  /** The primitive's own archive time. A system's isn't copied to it. */
  archived_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface NewPrimitive {
  name: string;
  notes: string;
  definition: Definition;
}

export interface PrimitiveChange extends NewPrimitive {
  expected_definition_version: number;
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

export function createPrimitive(systemId: number, primitive: NewPrimitive): Promise<Primitive> {
  return apiWrite("POST", `/systems/${systemId}/primitives`, primitive);
}

export function getPrimitive(id: number, signal?: AbortSignal): Promise<Primitive> {
  return apiFetch(`/primitives/${id}`, { signal });
}

export function updatePrimitive(id: number, change: PrimitiveChange): Promise<Primitive> {
  return apiWrite("PUT", `/primitives/${id}`, change);
}

export function archivePrimitive(id: number, expectedVersion: number): Promise<Primitive> {
  return apiWrite("POST", `/primitives/${id}/archive`, {
    expected_definition_version: expectedVersion,
  });
}

export function unarchivePrimitive(id: number, expectedVersion: number): Promise<Primitive> {
  return apiWrite("POST", `/primitives/${id}/unarchive`, {
    expected_definition_version: expectedVersion,
  });
}

/** "The next item was done". */
export function advanceRotation(id: number, expectedStateVersion: number): Promise<AdvanceAnswer> {
  return apiWrite("POST", `/primitives/${id}/rotation/advance`, {
    expected_state_version: expectedStateVersion,
  });
}

/** The cursor's item loses its turn. */
export function skipRotation(id: number, expectedStateVersion: number): Promise<SkipAnswer> {
  return apiWrite("POST", `/primitives/${id}/rotation/skip`, {
    expected_state_version: expectedStateVersion,
  });
}
