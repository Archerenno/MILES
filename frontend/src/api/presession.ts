import { apiFetch, apiWrite } from "./client";

/** One line of the checklist shown before a work block. Its text is private. */
export interface PresessionItem {
  id: number;
  text: string;
}

/** In the order of display. */
export interface PresessionItems {
  items: PresessionItem[];
}

export const ITEM_TEXT_MAX = 200;

const PATH = "/presession-items";

export function getPresessionItems(signal?: AbortSignal): Promise<PresessionItems> {
  return apiFetch(PATH, { signal });
}

export function addPresessionItem(text: string): Promise<PresessionItem> {
  return apiWrite("POST", PATH, { text });
}

export function changePresessionItem(id: number, text: string): Promise<PresessionItem> {
  return apiWrite("PATCH", `${PATH}/${id}`, { text });
}

export function deletePresessionItem(id: number): Promise<{ deleted: true }> {
  return apiWrite("DELETE", `${PATH}/${id}`);
}

/** `ids` names every item exactly once. */
export function orderPresessionItems(ids: number[]): Promise<PresessionItems> {
  return apiWrite("POST", `${PATH}/order`, { ids });
}
