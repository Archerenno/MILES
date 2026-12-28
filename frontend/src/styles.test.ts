import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

// Stylesheets aren't loaded in jsdom, so this reads the file as text.
const css = readFileSync("src/styles.css", "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
const root = /:root\s*\{[^}]*\}/.exec(css)?.[0] ?? "";
const rules = css.replace(root, "");

describe("styles.css", () => {
  it("has the colours of docs/design.md", () => {
    expect(root).toContain("--color-outline: #62676b;");
    expect(root).toContain("--color-line: #3a3d40;");
  });

  it("uses raw colours only in :root", () => {
    expect(rules).not.toBe(css);
    expect(rules).not.toMatch(/#[0-9a-f]{3,8}\b/i);
    expect(css).not.toMatch(/\b(rgb|hsl)a?\(/i);
  });

  it.each(["box-shadow", "text-shadow", "gradient", "filter"])("has no %s", (effect) => {
    expect(css).not.toContain(effect);
  });

  it("doesn't fill a button", () => {
    const buttons = [...rules.matchAll(/([^{}]*\.button[^{}]*)\{([^}]*)\}/g)];
    expect(buttons.length).toBeGreaterThan(0);
    for (const [, , declarations] of buttons) {
      expect(declarations?.replace("background: none;", "")).not.toContain("background");
    }
  });

  it.each([
    ".card p.message-text",
    ".card p.question-outcome",
    ".card .question-panel p.question-answer",
  ])(
    "keeps the lines of %s",
    (selector) => {
      const blocks = [...rules.matchAll(/([^{}]+)\{([^}]*)\}/g)].filter(([, selectors]) =>
        selectors!.split(",").some((each) => each.trim() === selector),
      );
      expect(blocks.some(([, , body]) => body!.includes("white-space: pre-wrap"))).toBe(true);
    },
  );
});
