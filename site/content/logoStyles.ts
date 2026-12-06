/**
 * The logo styles Brand Creator works in. The ids and words match the registry in
 * skills/brand-creator/scripts/styles.py, which is what the generator and builder read.
 */
export type LogoStyleId = "auto" | "letterform" | "geometric" | "wordmark" | "geometric-monogram";

export interface LogoStyle {
  id: LogoStyleId;
  name: string;
  description: string;
}

/** The newest style comes first, so the selector opens on it. */
export const logoStyles: LogoStyle[] = [
  {
    id: "geometric-monogram",
    name: "Geometric Monogram",
    description: "Custom-built letterforms, interlocking initials, angular geometry, and clever negative space.",
  },
  {
    id: "letterform",
    name: "Designed initial",
    description: "One initial built as an object: cut, folded or made from parts, never typed in a font.",
  },
  {
    id: "geometric",
    name: "Abstract geometry",
    description: "One to three flat shapes with a single geometric idea, like a cut disc or an offset tile.",
  },
];

export const logoStyleById = (id: LogoStyleId): LogoStyle | undefined => logoStyles.find((s) => s.id === id);
