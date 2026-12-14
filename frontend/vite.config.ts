import { dirname } from "node:path";
import { fileURLToPath } from "node:url";

import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

const repoRoot = dirname(dirname(fileURLToPath(import.meta.url)));

export default defineConfig(({ mode }) => {
  // Same rule as the backend: process environment first, then the repo-root .env.
  const port = loadEnv(mode, repoRoot, "MILES_").MILES_PORT || "8765";

  return {
    plugins: [react()],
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
