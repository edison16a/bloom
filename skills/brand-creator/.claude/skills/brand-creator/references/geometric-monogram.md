# Geometric Monogram

Custom-built letterforms, interlocking initials, angular geometry, and clever negative space.

The goal is a symbol that looks like art directed custom typography: two or three initials built into one mark, or one initial drawn as a distinctive object. It is never two letters typed in a font and set side by side, and never a generic icon (shield, lock, key, hexagon badge) with letters inside.

## The generator

`scripts/monogram.py` does the construction work so the concepts start from real geometry:

```bash
python3 -I scripts/monogram.py --name "Kestrel Exchange" --list
python3 -I scripts/monogram.py --name "Kestrel Exchange" --out brands/kestrel/candidates.json
python3 -I scripts/monogram.py --name "Quill" --initials QL --out brands/quill/candidates.json
```

1. **Initials.** One per word, plus capitals inside a word ("BrandForge" gives B and F). Small words like "the", "and", "of" are skipped. At most three letters. Pass `--initials` to choose letters yourself.
2. **Letters.** Every capital A to Z is drawn on one modular grid: cap height 12 units, one stroke weight (2.4) for every stem, bar and diagonal, chamfered corners, and diagonals that end in horizontal cuts. Centerlines are offset into filled polygons with sharp mitered joins. Nothing comes from a font.
3. **Constructions.** The initials are combined in genuinely different ways. A construction only runs where the letters support it honestly:

| Construction | What it does | Runs when |
|---|---|---|
| `ligature` | Two letters built on one shared stroke | both letters have ink along the touching edge |
| `spine` | A mirrored first letter and the second grow from one stem | both have a strong left edge and the first is not symmetric |
| `fused-cut` | A ligature or spine with one 45 degree cut through the join | a ligature or spine exists |
| `interlock` | One letter over the other, separated by a cut gap | the letter underneath stays readable |
| `weave` | The letters pass over and under each other once each | both keep at least 85 percent of their shape |
| `overlap` | Where the letters cross, the ink turns into negative space | both stay readable |
| `reveal` | A heavy first letter with the second carved out of it | the heavy letter keeps open counters |
| `stack` | One letter on the other, sharing a bar | one has a bottom bar and the other a top bar |
| `ligature-3` | Three letters on shared stems | every joint has ink on both sides |
| `slash` | One heavy letterform with a single diagonal cut | always, as the single letter option |
| `inline` | One heavy letterform with a thin line cut through every stroke | the heavy letter keeps open counters |
| `split` | One letter cut across its middle, the halves offset by half a module | the letter has stems on both sides |
| `rotation` | A letter interlocked with its own 180 degree turn | the letter stays readable |
| `notch` | One regular letterform with a reverse diagonal cut | always |

4. **Judging.** Each concept is measured on its geometry: how much of each letter is still visible as itself (not hidden under the other letter or its gap), how dense the ink is, and how compact the silhouette is. A concept where any letter drops below 70 percent visible is dropped, so a name never gets a forced, illegible combination. Two letter marks are listed before single letter marks, strongest first, one of each construction.
5. **Output.** A `candidates.json` with `"style": "geometric-monogram"`, the symbols, a note per symbol saying how it is built and its score, and wordmarks that suit the style.

## What to do with the concepts

1. Render them with `scripts/preview.py --candidates` and look at every one in color, in one color, as an app icon and at 32 and 16 px.
2. Keep the ones that read at once. Ask of each: can someone name both letters within a second? Does it look drawn, not typed? Is the silhouette strong enough to recognise in black at 16 px?
3. Improve the best ones by hand in the same file when it helps: adjust the overlap, move the cut, try the letters in the other order or pass other initials. Build any new symbol the same way: straight edged polygons and paths, one stroke weight, masks for cut outs, gaps of at least one twelfth of the cap height.
4. For the options sheet, choose three to five different constructions. A good sheet has a recognizable combination first (a ligature or a spine), one negative space idea (a reveal or an overlap), one interlock or weave, and one single letterform for comparison.
5. Pair the mark with a wordmark that has the same straight cut feel: Space Grotesk, Archivo, Geist, Unbounded, Sora or Chakra Petch, heavy and tight.

## Rules for this style

- Bold, solid geometric shapes with one consistent stroke weight.
- Sharp corners and intentional diagonal cuts. No curves and no round shapes: the builder refuses arcs, curves, circles, ellipses and rounded corners in this style.
- Shared geometry over placement: letters share stems, bars and edges, or cut into each other.
- Negative space on purpose: cut outs reveal a letter or separate two, they are never decoration.
- Flat and minimal: no gradients, shadows, 3D effects, outlines or extra details.
- Separate parts with gaps, never with color alone, so the black and white versions read.
- If the name only gives one letter, make one custom letterform. Never force two letters that do not combine.
- No shields, locks, keys, badges or abstract filler shapes around the letters.
