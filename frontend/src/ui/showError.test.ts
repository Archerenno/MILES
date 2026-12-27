import { describe, expect, it } from "vitest";

import { ApiError, type ApiErrorItem } from "../api/client";
import { showError, UNKNOWN_ERROR_TEXT } from "./showError";

const FIELDS = { title: ["title"], firstTag: ["tags", 0] };
const DETAIL = "Synthetic detail.";

const item = (loc: ApiErrorItem["loc"], msg: string) => ({ loc, msg, type: "t" });

function invalid(...errors: ApiErrorItem[]) {
  return new ApiError(422, { detail: DETAIL, code: "validation_failed", errors });
}

describe("showError", () => {
  it("puts each entry under the field with the same loc, and nothing in the status", () => {
    const error = invalid(item(["title"], "Too short."), item(["tags", 0], "Unknown tag."));

    expect(showError(error, FIELDS)).toEqual({
      fields: { title: "Too short.", firstTag: "Unknown tag." },
      status: null,
    });
  });

  it("keeps both messages of one field", () => {
    const error = invalid(item(["title"], "Too short."), item(["title"], "No tabs."));

    expect(showError(error, FIELDS).fields).toEqual({ title: "Too short. No tabs." });
  });

  it.each([
    ["an unknown name", ["notes"]],
    ["only the start of a field's loc", ["tags"]],
    ["longer than a field's loc", ["title", 0]],
    ["a different index", ["tags", 1]],
    ["an index sent as text", ["tags", "0"]],
    ["empty", []],
  ])("shows an entry in the status when its loc is %s", (_case, loc) => {
    expect(showError(invalid(item(loc, "Lost?")), FIELDS)).toEqual({
      fields: {},
      status: `${DETAIL} Lost?`,
    });
  });

  it("splits matched and unmatched entries", () => {
    const error = invalid(item(["title"], "Too short."), item([], "Not JSON."));

    expect(showError(error, FIELDS)).toEqual({
      fields: { title: "Too short." },
      status: `${DETAIL} Not JSON.`,
    });
  });

  it.each([
    ["no errors", new ApiError(409, { detail: DETAIL, code: "stale_order" })],
    ["an empty errors list", invalid()],
  ])("shows the detail of an error with %s", (_case, error) => {
    expect(showError(error, FIELDS)).toEqual({ fields: {}, status: DETAIL });
  });

  it("needs no fields", () => {
    expect(showError(invalid(item(["title"], "Too short.")))).toEqual({
      fields: {},
      status: `${DETAIL} Too short.`,
    });
  });

  it.each([
    ["an ApiError without a code", new ApiError(500, { detail: "Server text." })],
    ["a network failure", new TypeError("Failed to fetch")],
    ["a thrown string", "Server text."],
  ])("shows the fixed sentence for %s", (_case, error) => {
    expect(showError(error, FIELDS)).toEqual({ fields: {}, status: UNKNOWN_ERROR_TEXT });
  });
});
