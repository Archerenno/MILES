import { apiFetch } from "./client";

export interface Health {
  status: string;
  name: string;
  version: string;
  db_revision: string;
}

export function getHealth(signal?: AbortSignal): Promise<Health> {
  return apiFetch<Health>("/health", { signal });
}
