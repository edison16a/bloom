import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { brands } from "@/content/brands";
import { logoStyles } from "@/content/logoStyles";
import { brandPrompt } from "@/lib/prompts";

/** The registry the Brand Creator skill reads. The site must offer the same styles with the same words. */
const registry = readFileSync(path.resolve(__dirname, "../../skills/brand-creator/scripts/styles.py"), "utf8");

describe("logo styles", () => {
  it("every style on the site is a style the skill knows, with the same name and description", () => {
    for (const s of logoStyles) {
      expect(registry).toContain(`"id": "${s.id}"`);
      expect(registry).toContain(`"name": "${s.name}"`);
      expect(registry).toContain(`"description": "${s.description}"`);
    }
  });

  it("offers Geometric Monogram with its description", () => {
    const mono = logoStyles.find((s) => s.id === "geometric-monogram");
    expect(mono?.description).toBe("Custom-built letterforms, interlocking initials, angular geometry, and clever negative space.");
  });

  it("every style shows at least one brand made in it", () => {
    for (const s of logoStyles) expect(brands.some((b) => b.style === s.id), s.id).toBe(true);
  });

  it("every brand is labelled with a style the skill knows", () => {
    for (const b of brands) expect(registry).toContain(`"id": "${b.style}"`);
  });

  it("the copied prompt carries the style id the skill builds with", () => {
    for (const s of logoStyles) {
      const prompt = brandPrompt(s);
      expect(prompt).toContain(`style id "${s.id}"`);
      expect(prompt).toContain(s.name);
      expect(prompt).toContain("options sheet");
    }
  });
});
