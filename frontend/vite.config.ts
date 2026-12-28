import { execFileSync } from "node:child_process";
import { dirname } from "node:path";
import { fileURLToPath } from "node:url";

import react from "@vitejs/plugin-react";
import { loadEnv, type Plugin } from "vite";
import { defineConfig } from "vitest/config";

const repoRoot = dirname(dirname(fileURLToPath(import.meta.url)));

// Records the commit in dist/, for the update check in src/miles/update.py.
const buildCommit: Plugin = {
  name: "miles-build-commit",
  apply: "build",
  generateBundle() {
    let commit: string;
    try {
      commit = execFileSync("git", ["rev-parse", "HEAD"], { cwd: repoRoot, encoding: "utf8" });
    } catch {
      this.warn("no Git commit found, so MILES can't tell how old this build is");
      return;
    }
    this.emitFile({ type: "asset", fileName: "build-commit.txt", source: commit });
  },
};

export default defineConfig(({ mode }) => {
  // Same rule as the backend: process environment first, then the repo-root .env.
  // Deliberately not MILES_PORT: the dev server must never reach the real MILES.
  const port = Number(loadEnv(mode, repoRoot, "MILES_").MILES_DEV_API_PORT || "8775");
  // A whole number only, so nothing else can be slipped into the target URL.
  if (!Number.isInteger(port) || port < 1 || port > 65535 || port === 8765) {
    throw new Error(
      "MILES_DEV_API_PORT must be a port from 1 to 65535 other than 8765, " +
        "which is the real MILES: the dev server would write to its database.",
    );
  }

  return {
    plugins: [react(), buildCommit],
    build: {
      outDir: "dist",
      emptyOutDir: true,
    },
    server: {
      proxy: {
        // 127.0.0.1, not localhost: the backend binds IPv4 loopback only.
        "/api": `http://127.0.0.1:${port}`,
      },
    },
    test: {
      environment: "jsdom",
      setupFiles: ["./src/test-setup.ts"],
    },
  };
});
