"""Tests for the logo styles and the geometric monogram generator.

    python3 -m unittest discover -s tests          (from the repo root; Chrome is only needed for the build test)
"""
import json, os, re, shutil, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import monogram as M  # noqa: E402
import styles  # noqa: E402

try:
    import build_brand as B  # needs fontTools
except SystemExit:
    B = None

NAMES = ["Kestrel Exchange", "Nova Analytics", "Monolith Systems", "Helix Quantum Labs", "Orbit Works",
         "Zenith Cloud", "Bright Path", "Dune Edge", "Vertex", "Quill"]


class StyleRegistry(unittest.TestCase):
    def test_geometric_monogram_is_registered_with_its_description(self):
        s = styles.get("geometric-monogram")
        self.assertEqual(s["name"], "Geometric Monogram")
        self.assertEqual(s["description"], "Custom-built letterforms, interlocking initials, angular geometry, and clever negative space.")

    def test_existing_behavior_is_the_default(self):
        self.assertEqual(styles.get(None)["id"], "auto")
        self.assertEqual(styles.get("")["id"], "auto")
        self.assertEqual(styles.get("auto")["rules"], [])

    def test_unknown_style_is_refused(self):
        with self.assertRaises(SystemExit):
            styles.get("swirly")


class Initials(unittest.TestCase):
    def test_one_initial_per_word(self):
        self.assertEqual(M.initials("Kestrel Exchange"), ["K", "E"])
        self.assertEqual(M.initials("Helix Quantum Labs"), ["H", "Q", "L"])

    def test_small_words_and_symbols_are_skipped(self):
        self.assertEqual(M.initials("The Bright Path"), ["B", "P"])
        self.assertEqual(M.initials("Salt & Pepper"), ["S", "P"])

    def test_capitals_inside_a_word_count(self):
        self.assertEqual(M.initials("BrandForge"), ["B", "F"])

    def test_a_single_word_gives_one_initial(self):
        self.assertEqual(M.initials("Vertex"), ["V"])

    def test_at_most_three(self):
        self.assertEqual(len(M.initials("Alpha Beta Gamma Delta")), 3)


class Alphabet(unittest.TestCase):
    def test_every_capital_is_drawn_inside_the_cap_height(self):
        for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            g = M.letter(ch)
            self.assertIsNotNone(g, ch)
            x0, y0, x1, y1 = g.bbox()
            self.assertGreaterEqual(y0, -0.01, ch)
            self.assertLessEqual(y1, M.H + 0.01, ch)
            self.assertGreater(M.fill_ratio(g), 0.3, ch)

    def test_letters_have_one_stroke_weight(self):
        # A vertical stem is exactly one stroke wide: probe the left stem of letters that have one.
        for ch in "BDEFHKLMNPR":
            g = M.letter(ch)
            # A row that crosses only the stem: below the top bar, clear of where arms or diagonals join.
            row = {"K": 1.5, "N": 10.5, "M": 10.5}.get(ch, 3.6)
            run, x = 0, 0.025
            while M.contains(g, (x, row)):  # the unbroken run of ink from the left edge is the stem
                run, x = run + 1, x + 0.05
            self.assertAlmostEqual(run * 0.05, M.S, delta=0.15, msg=ch)

    def test_gaps_stay_open_at_16px(self):
        # The symbol is drawn about 14 px tall at 16 px, so a gap of H / 14 is still a pixel.
        self.assertGreaterEqual(M.GAP / M.H, 1 / 14.0)


class Concepts(unittest.TestCase):
    def test_every_name_gets_several_readable_concepts(self):
        for name in NAMES:
            found = M.concepts(name)
            self.assertGreaterEqual(len(found), 2, name)
            for c in found:
                self.assertGreaterEqual(c.visible, M.MIN_VISIBLE, "%s %s" % (name, c.id))

    def test_concepts_are_different_constructions(self):
        for name in NAMES:
            ids = [c.id for c in M.concepts(name)]
            self.assertEqual(len(ids), len(set(ids)), name)

    def test_two_initials_lead_with_two_letter_marks(self):
        for name in ["Kestrel Exchange", "Nova Analytics", "Monolith Systems", "Dune Edge"]:
            first = M.concepts(name)[0]
            self.assertGreater(len(set(p[0] for p in first.parts)), 1, name)

    def test_one_initial_gets_single_letterforms_only(self):
        for c in M.concepts("Vertex"):
            self.assertLessEqual(len(set(p[0] for p in c.parts)), 1)

    def test_strokes_are_shared_only_where_both_edges_have_ink(self):
        # V has almost no ink on its edges, so it can never share a stem.
        a, b = M._glyph("V"), M._glyph("H")
        self.assertIsNone(M.ligature(a, b))
        self.assertIsNotNone(M.ligature(M._glyph("N"), M._glyph("A")))

    def test_heavy_letters_keep_their_counters(self):
        self.assertIsNone(M._heavy("M"))
        self.assertIsNotNone(M._heavy("K"))

    def test_symbols_are_flat_straight_edged_svg(self):
        for name in NAMES:
            for c in M.concepts(name):
                self.assertNotRegex(c.svg, r"<\s*(text|circle|ellipse|linearGradient|radialGradient|filter|image)\b")
                for d in re.findall(r"\sd='([^']*)'", c.svg):
                    self.assertIsNone(re.search(r"[AaCcQqSsTt]", d), "%s %s has a curve" % (name, c.id))
                self.assertIn("{P}", c.svg)
                if "<mask" in c.svg:
                    self.assertIn("{U}", c.svg)

    def test_masks_have_unique_ids_inside_a_symbol(self):
        for name in NAMES:
            for c in M.concepts(name):
                ids = re.findall(r"<mask id='([^']+)'", c.svg)
                self.assertEqual(len(ids), len(set(ids)), "%s %s" % (name, c.id))


@unittest.skipIf(B is None, "fontTools is not installed")
class BuilderRules(unittest.TestCase):
    def test_monogram_symbols_pass_the_style_check(self):
        for c in M.concepts("Kestrel Exchange"):
            B.check_symbol(c.svg, c.id)
            B.check_style(c.svg, "geometric-monogram", c.id)

    def test_curves_and_round_shapes_are_refused_for_monograms(self):
        with self.assertRaises(SystemExit):
            B.check_style("<path d='M0 0A5 5 0 0 1 10 10Z' fill='{P}'/>", "geometric-monogram", "arc")
        with self.assertRaises(SystemExit):
            B.check_style("<circle r='5' fill='{P}'/>", "geometric-monogram", "circle")
        with self.assertRaises(SystemExit):
            B.check_style("<rect width='9' height='9' rx='3' fill='{P}'/>", "geometric-monogram", "rounded")

    def test_other_styles_keep_curves(self):
        B.check_style("<path d='M0 0A5 5 0 0 1 10 10Z' fill='{P}'/>", "auto", "arc")
        B.check_style("<circle r='5' fill='{P}'/>", None, "circle")


@unittest.skipIf(B is None or not (B.find_chrome() if B else None), "Chrome is needed to build a kit")
class BuildKit(unittest.TestCase):
    def test_a_monogram_brand_builds_a_full_kit(self):
        found = M.concepts("Nova Analytics")
        tmp = tempfile.mkdtemp(prefix="mono-")
        try:
            brand = {"name": "Nova Analytics", "style": "geometric-monogram", "colors": {"primary": "#6A2BFF", "ink": "#0E0E10", "paper": "#FFFFFF"},
                     "symbol": {"svg": found[0].svg, "idea": found[0].note}, "wordmark": {"font": "geist-800", "case": "lower", "tracking": -0.04},
                     "alternatives": [{"label": "Option 2", "symbol": {"svg": found[1].svg}}]}
            path = os.path.join(tmp, "brand.json")
            json.dump(brand, open(path, "w"))
            B.build(path, do_png=False)
            svg = open(os.path.join(tmp, "assets", "svg", "nova-analytics-symbol-black.svg")).read()
            self.assertIn("<path", svg)
            self.assertNotIn("{", svg)
            board = open(os.path.join(tmp, "brand-board.html")).read()
            self.assertIn("Geometric Monogram", board)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
