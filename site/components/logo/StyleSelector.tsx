"use client";

import { useState } from "react";
import { SetupPrompt } from "@/components/setup/SetupPrompt";
import { brands } from "@/content/brands";
import { logoStyles, type LogoStyleId } from "@/content/logoStyles";
import { brandPrompt } from "@/lib/prompts";
import { BrandCard } from "./BrandCard";
import styles from "./StyleSelector.module.css";

/**
 * Pick a logo style to see the brands made in it and copy a prompt that asks for a brand in that
 * style. The prompt carries the style id, which the Brand Creator skill reads and builds with.
 */
export function StyleSelector() {
  const [active, setActive] = useState<LogoStyleId>(logoStyles[0].id);
  const style = logoStyles.find((s) => s.id === active)!;
  const made = brands.filter((b) => b.style === active);
  return (
    <div>
      <div className={styles.tabs} role="tablist" aria-label="Logo style">
        {logoStyles.map((s) => (
          <button key={s.id} type="button" role="tab" aria-selected={s.id === active} className={styles.tab} onClick={() => setActive(s.id)}>
            {s.name}
          </button>
        ))}
      </div>
      <div className={styles.head} role="tabpanel">
        <p className={styles.desc}>{style.description}</p>
        <SetupPrompt prompt={brandPrompt(style)} label="Copy prompt for this style" showPrompt={false} bare />
      </div>
      <div className={styles.grid}>
        {made.map((b) => <BrandCard key={b.slug} brand={b} />)}
      </div>
    </div>
  );
}
