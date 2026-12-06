import type { LogoStyleId } from "./logoStyles";

/**
 * Brands made with the Brand Creator skill for this site. Each one went through the skill's own
 * workflow: candidates, an options sheet, then the full kit for option 1. The specs the builder read
 * sit next to the media as brand.json.
 */
export interface Brand {
  slug: string;
  /** The logo style id from skills/brand-creator/scripts/styles.py. */
  style: LogoStyleId;
  name: string;
  tagline: string;
  why: string;
  color: { name: string; hex: string };
  type: string;
  /** How many finished directions the options sheet showed. */
  options: number;
  /** Light colors carry dark marks on their tiles. */
  darkOnColor?: boolean;
  kit?: string;
}

const media = (slug: string, file: string) => `/media/brands/${slug}/${file}`;

export const brandFiles = (slug: string) => ({
  logo: media(slug, "logo-horizontal-reverse.svg"),
  logoColor: media(slug, "logo-horizontal-color.svg"),
  stacked: media(slug, "logo-stacked-reverse.svg"),
  symbol: media(slug, "symbol-color.svg"),
  symbolWhite: media(slug, "symbol-white.svg"),
  wordmark: media(slug, "wordmark-reverse.svg"),
  appIcon: media(slug, "app-icon.svg"),
  options: media(slug, "options.webp"),
  board: media(slug, "board.webp"),
});

export const brands: Brand[] = [
  {
    slug: "vela",
    style: "geometric",
    name: "Vela",
    tagline: "Reusable launch for small satellites",
    why: "Vela is Latin for sail, so the mark is one sail cut by the line of an orbit. The A in the wordmark is drawn open, like a nose cone.",
    color: { name: "Ignition Orange", hex: "#FF4F1A" },
    type: "Archivo 800, capitals",
    options: 4,
    kit: media("vela", "vela-brand-kit.zip"),
  },
  {
    slug: "bloom",
    style: "letterform",
    name: "Bloom",
    tagline: "Art, a launch film and a logo for your idea",
    why: "A lowercase b whose bowl is one petal, so the initial and the name say the same thing. It is the logo on this site.",
    color: { name: "Bloom Pink", hex: "#FF3D9A" },
    type: "Geist 800, lowercase",
    options: 4,
  },
  {
    slug: "kite",
    style: "letterform",
    name: "Kite",
    tagline: "Payments for independent shops",
    why: "A k made from one diamond folded along its spine, the way a paper kite is built.",
    color: { name: "Till Green", hex: "#00B86B" },
    type: "Plus Jakarta Sans 800, lowercase",
    options: 3,
  },
  {
    slug: "halo",
    style: "geometric",
    name: "Halo",
    tagline: "Agents that answer support tickets",
    why: "Two discs overlapping, so the halo is the light left around a shadow.",
    color: { name: "Ember", hex: "#FF6A00" },
    type: "Geist 800, lowercase",
    options: 2,
  },
  {
    slug: "tessel",
    style: "letterform",
    name: "Tessel",
    tagline: "Build caching for monorepos",
    why: "A T cut out of a square tile, the initial set into the grid it builds.",
    color: { name: "Volt", hex: "#C6F432" },
    type: "Space Grotesk 700, lowercase",
    options: 3,
    darkOnColor: true,
  },
  {
    slug: "kestrel",
    style: "geometric-monogram",
    name: "Kestrel Exchange",
    tagline: "Trading infrastructure for small funds",
    why: "A mirrored E and a K grow out of one shared spine, so the mark reads from both sides.",
    color: { name: "Exchange Blue", hex: "#1B3BFF" },
    type: "Space Grotesk 700, capitals",
    options: 4,
    kit: media("kestrel", "kestrel-exchange-brand-kit.zip"),
  },
  {
    slug: "nova",
    style: "geometric-monogram",
    name: "Nova Analytics",
    tagline: "Product analytics for mobile teams",
    why: "N and A are built on one common stroke, with the A drawn as a square arch.",
    color: { name: "Nova Violet", hex: "#6A2BFF" },
    type: "Geist 800, lowercase",
    options: 4,
  },
  {
    slug: "helix",
    style: "geometric-monogram",
    name: "Helix Quantum",
    tagline: "Quantum compute you can rent by the hour",
    why: "An H carved out of a heavy Q, so the second letter lives in the first one's negative space.",
    color: { name: "Qubit Teal", hex: "#00A894" },
    type: "Archivo 800, capitals",
    options: 3,
  },
];

/** Logos from the skill's own test runs, made by agents that had only the skill. */
export const testRuns = [
  { name: "Nook", note: "a savings app", image: "/media/brands/tests/nook.webp" },
  { name: "Tidepool", note: "a developer tool", image: "/media/brands/tests/tidepool.webp" },
  { name: "Lumen Labs", note: "an AI accounting company", image: "/media/brands/tests/lumen-labs.webp" },
  { name: "Ferrite", note: "a chip maker", image: "/media/brands/tests/ferrite.webp" },
];

export const featuredBrand = brands[0];

/** The four brands the home page shows next to the featured one, led by the newest style. */
export const homeBrands = ["kestrel", "nova", "helix", "bloom"].map((slug) => brands.find((b) => b.slug === slug)!);

/** Figures from the skill's README and its builder output. */
export const brandFigures = [
  { figure: "8,332", label: "real logos studied" },
  { figure: "3 to 5", label: "options before the kit" },
  { figure: "60", label: "files in every kit" },
  { figure: "1", label: "spec file to change it all" },
];
