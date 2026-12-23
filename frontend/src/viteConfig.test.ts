// @vitest-environment node
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import config from "../vite.config";

// No .env is read, so a developer's repo-root file can't change the result.
// Variables still come from process.env, which each test sets for itself.
vi.mock("vite", async (importOriginal) => {
  const vite = await importOriginal<typeof import("vite")>();
  return {
    ...vite,
    loadEnv: (mode: string, _envDir: string, prefixes: string) =>
      vite.loadEnv(mode, false, prefixes),
  };
});

const target = () => config({ mode: "test", command: "serve" }).server?.proxy?.["/api"];

describe("the dev server's proxy target", () => {
  beforeEach(() => {
    vi.stubEnv("MILES_DEV_API_PORT", undefined);
    vi.stubEnv("MILES_PORT", undefined);
  });
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("is port 8775 by default, whatever MILES_PORT says", () => {
    vi.stubEnv("MILES_PORT", "8765");
    expect(target()).toBe("http://127.0.0.1:8775");
  });

  it("follows a valid MILES_DEV_API_PORT", () => {
    vi.stubEnv("MILES_DEV_API_PORT", "9001");
    expect(target()).toBe("http://127.0.0.1:9001");
  });

  it.each(["8765", "08765", "abc"])("refuses %s", (value) => {
    vi.stubEnv("MILES_DEV_API_PORT", value);
    expect(target).toThrow("MILES_DEV_API_PORT must be a port");
  });
});
