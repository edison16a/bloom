"""Generate geometric monogram symbols: custom built letterforms combined into one mark.

    python3 -I scripts/monogram.py --name "Kestrel Exchange" --out brands/kestrel/candidates.json
    python3 -I scripts/monogram.py --name "Vertex" --initials V --out brands/vertex/candidates.json
    python3 -I scripts/monogram.py --name "Kestrel Exchange" --list         (print the concepts, write nothing)

Letters are not typed in a font. Each one is drawn on a modular grid (cap height 12 units, one stroke
weight for every stem, bar and diagonal) from centerlines that are offset into filled polygons with
sharp mitered corners. Diagonals end in horizontal cuts. Then the initials are combined with
different constructions, so the concepts are genuinely different marks rather than variations:

    ligature      two letters fused on one shared stem
    spine         a mirrored first letter and the second letter growing from one shared spine
    weave         the letters pass over and under each other once each
    fused-cut     the ligature with one 45 degree cut through the join
    interlock     one letter laid over the other, separated by a cut gap
    overlap       the letters overlap and the overlap turns into negative space
    reveal        a heavy first letter with the second letter cut out of it
    stack         one letter on top of the other, sharing a horizontal bar
    rotation      a letter and its own 180 degree turn, interlocked
    slash         a single heavy letterform with one diagonal cut
    inline        a single heavy letterform with its own thin line cut through it
    split         a single letterform cut across its middle, the halves offset by half a module
    notch         a single regular letterform with one reverse diagonal cut

Two letters only share a stroke where both have ink along the touching edge, heavy letters are only
used while their counters stay open, and every concept is scored on how much of each letter is still
readable, how dense the ink is and how compact the silhouette is. Concepts where a letter drops below
70 percent visible are dropped, so a name never gets a forced, illegible combination.

Every concept is flat, one color safe (parts are separated by gaps, never by color alone), uses
only straight edges, and keeps every gap at least 1/14 of the cap height so it still opens up at
16 px. The output is a candidates.json for scripts/preview.py with "style": "geometric-monogram",
plus wordmarks that suit the style. The agent renders it, looks, keeps the strongest and refines.
"""
import argparse, json, math, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from styles import STYLES  # noqa: E402

H = 12.0          # cap height in grid units
S = 2.4           # stroke weight, the same for every stem, bar and diagonal
C = 2.4           # chamfer on angular corners
GAP = 1.0         # cut gap between letters; 12 / 1.0 keeps it about 1 px at 16 px
MITER = 2.2       # miters longer than this many half strokes are cut flat (a sharp bevel)

STOP_WORDS = {"the", "and", "of", "for", "a", "an", "&", "+"}


# ---------------------------------------------------------------- geometry

def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _norm(v):
    d = math.hypot(v[0], v[1]) or 1.0
    return (v[0] / d, v[1] / d)


def _left(v):
    """Unit normal to the left of direction v (y grows downward)."""
    n = _norm(v)
    return (n[1], -n[0])


def _intersect(p, d, q, e):
    """Intersection of the lines p + t d and q + u e, or None when they are parallel."""
    den = d[0] * e[1] - d[1] * e[0]
    if abs(den) < 1e-9:
        return None
    t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / den
    return (p[0] + t * d[0], p[1] + t * d[1])


def _offset_side(pts, half, closed, sign):
    """One side of a thick polyline with mitered joins; long miters become a flat bevel."""
    n = len(pts)
    segs = list(range(n if closed else n - 1))
    lines = []
    for i in segs:
        a, b = pts[i], pts[(i + 1) % n]
        d = _sub(b, a)
        nl = _left(d)
        off = (nl[0] * half * sign, nl[1] * half * sign)
        lines.append(((a[0] + off[0], a[1] + off[1]), d, (b[0] + off[0], b[1] + off[1])))
    out = []
    if not closed:
        out.append(lines[0][0])
    joins = range(len(lines)) if closed else range(1, len(lines))
    for j in joins:
        l1, l2 = lines[j - 1], lines[j]
        x = _intersect(l1[0], l1[1], l2[0], l2[1])
        corner = pts[j % n]
        if x is None:
            out.append(l1[2])
        elif math.hypot(x[0] - corner[0], x[1] - corner[1]) > MITER * half:
            out.extend([l1[2], l2[0]])
        else:
            out.append(x)
    if not closed:
        out.append(lines[-1][2])
    return out


def _area(poly):
    return sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1] for i in range(len(poly))) / 2.0


def _clip(poly, y0, y1):
    """Clip a polygon to the band y0 <= y <= y1, so diagonals end in horizontal cuts."""
    def half(poly, inside, cross):
        out = []
        for i in range(len(poly)):
            p, q = poly[i - 1], poly[i]
            if inside(q):
                if not inside(p):
                    out.append(cross(p, q))
                out.append(q)
            elif inside(p):
                out.append(cross(p, q))
        return out

    def at(y):
        return lambda p, q: (p[0] + (q[0] - p[0]) * (y - p[1]) / (q[1] - p[1]), y)

    poly = half(poly, lambda p: p[1] >= y0, at(y0))
    if poly:
        poly = half(poly, lambda p: p[1] <= y1, at(y1))
    return poly


class Glyph:
    """A letter as filled polygons. `solids` fill with nonzero, `rings` are (outer, inner) pairs with a counter."""

    def __init__(self, solids, rings, width, height=H, stroke=S):
        self.solids, self.rings, self.width, self.height, self.stroke = solids, rings, width, height, stroke

    def map(self, f, width=None, height=None):
        return Glyph([[f(p) for p in poly] for poly in self.solids],
                     [([f(p) for p in o], [f(p) for p in i]) for o, i in self.rings],
                     self.width if width is None else width, self.height if height is None else height, self.stroke)

    def moved(self, dx=0.0, dy=0.0, k=1.0):
        return self.map(lambda p: (p[0] * k + dx, p[1] * k + dy), self.width * k, self.height * k)

    def turned(self):
        """The same letter rotated 180 degrees inside its own box."""
        w, h = self.width, self.height
        return self.map(lambda p: (w - p[0], h - p[1]))

    def bbox(self):
        pts = [p for poly in self.solids for p in poly] + [p for o, _ in self.rings for p in o]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)


def build_glyph(strokes, rings, width, stroke=S, height=H):
    half = stroke / 2.0
    solids = []
    for pts in strokes:
        left = _offset_side(pts, half, False, 1)
        right = _offset_side(pts, half, False, -1)
        poly = _clip(left + right[::-1], 0.0, height)
        if len(poly) >= 3:
            solids.append(poly if _area(poly) > 0 else poly[::-1])
    ring_polys = []
    for pts in rings:
        one, two = _offset_side(pts, half, True, 1), _offset_side(pts, half, True, -1)
        ring_polys.append((one, two) if abs(_area(one)) > abs(_area(two)) else (two, one))
    return Glyph(solids, ring_polys, width, height, stroke)


# ---------------------------------------------------------------- the alphabet

WIDE = {"M": 11.0, "W": 12.4}
NARROW = {"I": None, "J": 7.4, "L": 7.6, "T": 8.6, "F": 8.0, "E": 8.0, "S": 8.6, "Z": 8.6}


def letter(ch, stroke=S, width=None):
    """Draw one capital on the grid. Centerlines sit half a stroke in from the box, so outer edges land on it."""
    ch = ch.upper()
    s, h = stroke, stroke / 2.0
    if ch == "I":
        w = s
    else:
        w = width or WIDE.get(ch) or NARROW.get(ch) or 9.2
    L, R, T, B, M = h, w - h, h, H - h, H / 2.0
    # Chamfers grow with the stroke but never past a third of the space inside the strokes.
    c = min(C * (stroke / S), 0.35 * min(R - L, B - T))
    e = 1.6 * s  # how far diagonals run past the band before the horizontal cut
    st, ri = [], []
    if ch == "A":
        st += [[(L, H), (L, T + c), (L + c, T), (R - c, T), (R, T + c), (R, H)], [(L, M + h), (R, M + h)]]
    elif ch == "B":
        ri += [[(L, T), (R - c, T), (R, T + c), (R, M), (L, M)], [(L, M), (R, M), (R, B - c), (R - c, B), (L, B)]]
    elif ch == "C":
        st += [[(w, T), (L + c, T), (L, T + c), (L, B - c), (L + c, B), (w, B)]]
    elif ch == "D":
        ri += [[(L, T), (R - c, T), (R, T + c), (R, B - c), (R - c, B), (L, B)]]
    elif ch == "E":
        st += [[(w, T), (L, T), (L, B), (w, B)], [(L, M), (w - 0.6, M)]]
    elif ch == "F":
        st += [[(w, T), (L, T), (L, H)], [(L, M), (w - 0.6, M)]]
    elif ch == "G":
        st += [[(w, T), (L + c, T), (L, T + c), (L, B - c), (L + c, B), (R, B), (R, M), (w / 2.0, M)]]
    elif ch == "H":
        st += [[(L, 0), (L, H)], [(R, 0), (R, H)], [(L, M), (R, M)]]
    elif ch == "I":
        st += [[(h, 0), (h, H)]]
    elif ch == "J":
        st += [[(R, 0), (R, B - c), (R - c, B), (L, B), (L, B - c)]]
    elif ch == "K":
        # Both arms start inside the stem and the lower arm starts above the upper one's foot, so the
        # junction is one solid wedge with no notch.
        st += [[(L, 0), (L, H)], [(L, M + s * 0.6), (R + e * 0.5, -e)], [(L, M - s * 0.9), (R + e * 0.5, H + e)]]
    elif ch == "L":
        st += [[(L, 0), (L, B), (w, B)]]
    elif ch == "M":
        st += [[(L, 0), (L, H)], [(R, 0), (R, H)], [(L - h * 0.2, -e), (w / 2.0 + h * 0.7, M + s + h)], [(R + h * 0.2, -e), (w / 2.0 - h * 0.7, M + s + h)]]
    elif ch == "N":
        st += [[(L, 0), (L, H)], [(R, 0), (R, H)], [(L - h * 0.15, -e * 0.4), (R + h * 0.15, H + e * 0.4)]]
    elif ch == "O":
        ri += [[(L + c, T), (R - c, T), (R, T + c), (R, B - c), (R - c, B), (L + c, B), (L, B - c), (L, T + c)]]
    elif ch == "P":
        st += [[(L, H), (L, T), (R - c, T), (R, T + c), (R, M + h - c), (R - c, M + h), (L, M + h)]]
    elif ch == "Q":
        ri += [[(L + c, T), (R - c, T), (R, T + c), (R, B - c), (R - c, B), (L + c, B), (L, B - c), (L, T + c)]]
        st += [[(w / 2.0 + h, M + s * 0.6), (w + e * 0.4, H + e)]]
    elif ch == "R":
        st += [[(L, H), (L, T), (R - c, T), (R, T + c), (R, M + h - c), (R - c, M + h), (L, M + h)],
               [(w / 2.0, M + h), (R + e * 0.35, H + e)]]
    elif ch == "S":
        st += [[(w, T), (L + c, T), (L, T + c), (L, M), (R, M), (R, B - c), (R - c, B), (0, B)]]
    elif ch == "T":
        st += [[(0, T), (w, T)], [(w / 2.0, T), (w / 2.0, H)]]
    elif ch == "U":
        st += [[(L, 0), (L, B - c), (L + c, B), (R - c, B), (R, B - c), (R, 0)]]
    elif ch == "V":
        st += [[(L - e * 0.3, -e), (w / 2.0, B + h * 0.2), (R + e * 0.3, -e)]]
    elif ch == "W":
        st += [[(L - e * 0.15, -e), (w * 0.3, H + e)], [(w * 0.3, H + e), (w / 2.0, -e)],
               [(w / 2.0, -e), (w * 0.7, H + e)], [(w * 0.7, H + e), (R + e * 0.15, -e)]]
    elif ch == "X":
        st += [[(L - e * 0.3, -e), (R + e * 0.3, H + e)], [(R + e * 0.3, -e), (L - e * 0.3, H + e)]]
    elif ch == "Y":
        st += [[(L - e * 0.3, -e), (w / 2.0, M)], [(R + e * 0.3, -e), (w / 2.0, M)], [(w / 2.0, M - h), (w / 2.0, H)]]
    elif ch == "Z":
        st += [[(0, T), (R, T), (L, B), (w, B)]]
    else:
        return None
    return build_glyph(st, ri, w, stroke)


# ---------------------------------------------------------------- SVG

def _d(poly):
    return "M" + "L".join("%s %s" % (_f(x), _f(y)) for x, y in poly) + "Z"


def _f(v):
    s = "%.2f" % v
    s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def paths(g, fill, extra=""):
    """A glyph as SVG paths: solid strokes in one nonzero path, each bowl with its counter in an evenodd path."""
    out = []
    if g.solids:
        out.append("<path d='%s' fill='%s'%s/>" % ("".join(_d(p) for p in g.solids), fill, extra))
    for outer, inner in g.rings:
        out.append("<path d='%s%s' fill='%s' fill-rule='evenodd'%s/>" % (_d(outer), _d(inner), fill, extra))
    return "".join(out)


def knockout(g, gap):
    """A glyph drawn in black for a mask, grown by `gap` on every side so it cuts a clean channel."""
    return paths(g, "#000", " stroke='#000' stroke-width='%s' stroke-linejoin='miter'" % _f(gap * 2))


def masked(content, cut, uid):
    """content with cut removed, through a mask. {U} is made unique by the builder."""
    return ("<mask id='m%s{U}'><rect x='-50' y='-50' width='200' height='200' fill='#fff'/>%s</mask>"
            "<g mask='url(#m%s{U})'>%s</g>" % (uid, cut, uid, content))


# ---------------------------------------------------------------- measuring
# Concepts are judged on the geometry itself, not on looks alone: how much of each letter is still
# visible in the finished mark, how dense the ink is, and the proportions of the whole.

def _in_poly(p, poly):
    x, y = p
    inside = False
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i - 1], poly[i]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def _seg_dist(p, a, b):
    vx, vy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / ((vx * vx + vy * vy) or 1.0)))
    return math.hypot(p[0] - a[0] - t * vx, p[1] - a[1] - t * vy)


def contains(g, p):
    if any(_in_poly(p, poly) for poly in g.solids):
        return True
    return any(_in_poly(p, o) and not _in_poly(p, i) for o, i in g.rings)


def near(g, p, d):
    """Inside the glyph or within d of its outline: the shape a knockout gap cuts."""
    if contains(g, p):
        return True
    for poly in g.solids + [r for pair in g.rings for r in pair]:
        for i in range(len(poly)):
            if _seg_dist(p, poly[i - 1], poly[i]) <= d:
                return True
    return False


class Concept:
    """One monogram idea: its SVG body, a plain note, and the geometry needed to judge it."""

    def __init__(self, cid, svg, note, ink, parts, box):
        # parts: (letter, region, visible). visible tells which points of the region still read as that
        # letter: not hidden under the other letter or its gap. Without it, any ink in the region counts.
        self.id, self.svg, self.note, self.ink, self.parts, self.box = cid, svg, note, ink, parts, box
        self.score, self.visible, self.density, self.aspect = 0.0, 1.0, 0.0, 1.0

    def measure(self, step=0.2):
        x0, y0, x1, y1 = self.box
        xs = [x0 + step * (i + 0.5) for i in range(int((x1 - x0) / step))]
        ys = [y0 + step * (j + 0.5) for j in range(int((y1 - y0) / step))]
        pts = [(x, y) for y in ys for x in xs]
        ink = [p for p in pts if self.ink(p)]
        self.density = len(ink) / float(len(pts) or 1)
        lo = [min(p[0] for p in ink), min(p[1] for p in ink)] if ink else [x0, y0]
        hi = [max(p[0] for p in ink), max(p[1] for p in ink)] if ink else [x1, y1]
        self.aspect = (hi[0] - lo[0]) / max(hi[1] - lo[1], 1e-6)
        inkset = set(ink)
        vis = []
        for part in self.parts:
            own = [p for p in pts if part[1](p)]
            seen = part[2] if len(part) > 2 else (lambda p: p in inkset)
            vis.append(sum(1 for p in own if seen(p)) / float(len(own) or 1))
        self.visible = min(vis) if vis else 1.0
        # Readable parts first, then a balanced density and a compact, roughly square silhouette.
        dens = 1.0 - min(1.0, abs(self.density - 0.48) / 0.3)
        shape = 1.0 - min(1.0, abs(math.log(self.aspect / 1.1)) / 1.0)
        self.score = round(0.55 * self.visible + 0.25 * shape + 0.2 * dens, 3)
        return self


def _an(ch):
    """The letter with its article, like "an E" or "a K"."""
    return ("an " if ch in "AEFHILMNORSX" else "a ") + ch


def fill_ratio(g, step=0.25):
    """How much of its own box a letter fills. A heavy letter whose counters close up reads as a block."""
    x0, y0, x1, y1 = g.bbox()
    pts = [(x0 + step * (i + 0.5), y0 + step * (j + 0.5)) for j in range(int((y1 - y0) / step)) for i in range(int((x1 - x0) / step))]
    return sum(1 for p in pts if contains(g, p)) / float(len(pts) or 1)


HEAVIER_BY = 0.12   # a heavy letter may fill this much more of its box than the regular one
MAX_FILL = 0.84     # and never more than this, or it is a slab rather than a letter


def _heavy(ch, weights=(2.2, 1.9, 1.6, 1.35)):
    """The heaviest version of a letter whose counters stay open, or None when even the lightest closes up."""
    limit = min(MAX_FILL, fill_ratio(letter(ch)) + HEAVIER_BY)
    for k in weights:
        g = letter(ch, stroke=S * k, width=letter(ch).width + (k - 1) * S * 1.2)
        if g is not None and fill_ratio(g) <= limit:
            return g
    return None


def side_ink(g, side, step=0.25):
    """How much of the letter's height has ink in the stroke wide strip on its left or right edge."""
    x0, _, x1, _ = g.bbox()
    xs = [x0 + 0.2, x0 + g.stroke - 0.2] if side == "left" else [x1 - g.stroke + 0.2, x1 - 0.2]
    rows = [step * (j + 0.5) for j in range(int(H / step))]
    return sum(1 for y in rows if all(contains(g, (x, y)) for x in xs)) / float(len(rows))


SHARED_EDGE = 0.55   # two letters may share a stroke when both have ink along this much of the touching edge


def _box(*gs, pad=1.5):
    bs = [g.bbox() for g in gs]
    return (min(b[0] for b in bs) - pad, min(b[1] for b in bs) - pad, max(b[2] for b in bs) + pad, max(b[3] for b in bs) + pad)


# ---------------------------------------------------------------- letter anatomy
# Which constructions are honest for a pair depends on the letters themselves: two letters only share
# a stroke where both really have ink along the touching edge (measured by side_ink), and only stack
# where one has a bottom bar and the other a top bar.

TOP_BAR = set("BCDEFGOPQRSTZ")
BOTTOM_BAR = set("BCDEGJLOQSUZ")
SYMMETRIC = set("AHIMOTUVWXY")


def mirrored(g):
    w = g.width
    m = g.map(lambda p: (w - p[0], p[1]))
    m.char = g.char
    return m


def _cut_band(x_top, x_bottom, y0=-2.0, y1=H + 2.0):
    """A black parallelogram for a mask: one straight diagonal cut GAP wide."""
    return "<path d='M%s %sL%s %sL%s %sL%s %sZ' fill='#000'/>" % (
        _f(x_top - GAP / 2), _f(y0), _f(x_top + GAP / 2), _f(y0), _f(x_bottom + GAP / 2), _f(y1), _f(x_bottom - GAP / 2), _f(y1))


def _in_band(p, x_top, x_bottom, y0=-2.0, y1=H + 2.0):
    t = (p[1] - y0) / (y1 - y0)
    x = x_top + (x_bottom - x_top) * t
    return abs(p[0] - x) <= GAP / 2


# ---------------------------------------------------------------- constructions
# Each returns a Concept or None when the letters do not support it honestly.

def ligature(a, b, P="{P}"):
    """Two letters fused where the first one's right stem is the second one's left stem."""
    if side_ink(a, "right") < SHARED_EDGE or side_ink(b, "left") < SHARED_EDGE:
        return None
    gb = b.moved(a.width - a.stroke)
    return Concept("ligature", paths(a, P) + paths(gb, P), "Shared stem ligature: %s and %s are built on one common stroke" % (a.char, b.char),
                   lambda p: contains(a, p) or contains(gb, p), [(a.char, lambda p: contains(a, p)), (b.char, lambda p: contains(gb, p))], _box(a, gb))


def spine(a, b, P="{P}"):
    """A mirrored first letter and the second letter grow from one shared vertical spine."""
    if side_ink(a, "left") < SHARED_EDGE or side_ink(b, "left") < SHARED_EDGE or a.char in SYMMETRIC:
        return None
    ma = mirrored(a)
    gb = b.moved(a.width - a.stroke)
    return Concept("spine", paths(ma, P) + paths(gb, P),
                   "Shared spine: a mirrored %s and a %s grow out of one stem, so the mark reads both ways" % (a.char, b.char),
                   lambda p: contains(ma, p) or contains(gb, p), [(a.char, lambda p: contains(ma, p)), (b.char, lambda p: contains(gb, p))], _box(ma, gb))


def weave(a, b, P="{P}"):
    """The letters cross twice: the second is on top in the upper half and underneath in the lower half."""
    gb = b.moved(a.width - 1.3 * a.stroke)
    mid = H / 2.0
    top = "<mask id='mt{U}'><rect x='-50' y='-50' width='200' height='%s' fill='#fff'/></mask>" % _f(mid + 50)
    bot = "<mask id='mb{U}'><rect x='-50' y='%s' width='200' height='200' fill='#fff'/></mask>" % _f(mid)
    upper = masked(paths(a, P), knockout(gb, GAP), "wa") + paths(gb, P)
    lower = masked(paths(gb, P), knockout(a, GAP), "wb") + paths(a, P)
    svg = top + bot + "<g mask='url(#mt{U})'>%s</g><g mask='url(#mb{U})'>%s</g>" % (upper, lower)

    def ink(p):
        if p[1] < mid:
            return contains(gb, p) or (contains(a, p) and not near(gb, p, GAP))
        return contains(a, p) or (contains(gb, p) and not near(a, p, GAP))
    return Concept("weave", svg, "Woven initials: %s and %s pass over and under each other once each" % (a.char, b.char), ink,
                   [(a.char, lambda p: contains(a, p), lambda p: p[1] >= mid or not near(gb, p, GAP)),
                    (b.char, lambda p: contains(gb, p), lambda p: p[1] < mid or not near(a, p, GAP))], _box(a, gb))


def interlock(a, b, P="{P}"):
    """The second letter lies over the first one's open side, separated by a cut gap."""
    gb = b.moved(a.width - 1.0 * a.stroke)
    return Concept("interlock", masked(paths(a, P), knockout(gb, GAP), "i") + paths(gb, P),
                   "Interlock: %s laid over %s, separated by a cut gap that keeps both readable in one color" % (b.char, a.char),
                   lambda p: contains(gb, p) or (contains(a, p) and not near(gb, p, GAP)),
                   [(a.char, lambda p: contains(a, p), lambda p: not near(gb, p, GAP)), (b.char, lambda p: contains(gb, p))], _box(a, gb))


def overlap(a, b, P="{P}"):
    """Where the letters overlap the shape opens up, so the crossing becomes negative space."""
    gb = b.moved(a.width - 2.4 * a.stroke)
    svg = masked(paths(a, P), paths(gb, "#000"), "x") + masked(paths(gb, P), paths(a, "#000"), "y")
    return Concept("overlap", svg, "Negative overlap: where %s and %s cross, the ink turns into negative space" % (a.char, b.char),
                   lambda p: contains(a, p) != contains(gb, p),
                   [(a.char, lambda p: contains(a, p), lambda p: not contains(gb, p)),
                    (b.char, lambda p: contains(gb, p), lambda p: not contains(a, p))], _box(a, gb))


def reveal(a, b, P="{P}"):
    """A heavy first letter with the second one carved out of its body."""
    heavy = _heavy(a.char)
    small = letter(b.char, stroke=S * 0.7)
    if heavy is None or small is None:
        return None
    k = 0.66
    sb = small.moved((heavy.width - small.width * k) / 2.0, (H - H * k) / 2.0, k)
    return Concept("reveal", masked(paths(heavy, P), paths(sb, "#000"), "r"),
                   "Negative space reveal: %s carved out of a heavy %s" % (_an(b.char), a.char),
                   lambda p: contains(heavy, p) and not contains(sb, p),
                   [(a.char, lambda p: contains(heavy, p), lambda p: not contains(sb, p)),
                    (b.char, lambda p: contains(sb, p), lambda p: contains(heavy, p))], _box(heavy))


def stack(a, b, P="{P}"):
    """One letter over the other, where the first one's bottom bar is the second one's top bar."""
    if a.char not in BOTTOM_BAR or b.char not in TOP_BAR:
        return None
    w = max(a.width, b.width)
    ga = a.moved((w - a.width) / 2.0)
    gb = b.moved((w - b.width) / 2.0, H - b.stroke)
    return Concept("stack", paths(ga, P) + paths(gb, P), "Stacked monogram: %s sits on %s and they share one bar" % (a.char, b.char),
                   lambda p: contains(ga, p) or contains(gb, p), [(a.char, lambda p: contains(ga, p)), (b.char, lambda p: contains(gb, p))], _box(ga, gb))


def fused_cut(base):
    """Any fused concept with one 45 degree cut through the join: the single custom detail."""
    if base is None or base.id not in ("ligature", "spine"):
        return None
    x0, _, x1, _ = base.box
    xm = (x0 + x1) / 2.0
    xt, xb = xm + H * 0.5, xm - H * 0.5
    svg = masked(base.svg.replace("{U}", "c{U}"), _cut_band(xt, xb), "f")
    letters = " and ".join(part[0] for part in base.parts)
    return Concept("fused-cut", svg, "Fused cut: %s joined on one stroke, with one diagonal cut through the join" % letters,
                   lambda p: base.ink(p) and not _in_band(p, xt, xb), base.parts, base.box)


def rotation(a, P="{P}"):
    """A letter and its own half turn, interlocked into one symmetric mark."""
    turned = a.turned().moved(a.width - 1.5 * a.stroke)
    turned.char = a.char
    return Concept("rotation", masked(paths(a, P), knockout(turned, GAP), "t") + paths(turned, P),
                   "Rotational monogram: %s interlocked with its own 180 degree turn" % a.char,
                   lambda p: contains(turned, p) or (contains(a, p) and not near(turned, p, GAP)),
                   [(a.char, lambda p: contains(a, p), lambda p: not near(turned, p, GAP)), (a.char, lambda p: contains(turned, p))], _box(a, turned))


def slash(a, P="{P}"):
    """A single heavy letterform with one diagonal cut."""
    heavy = _heavy(a.char, (1.6, 1.4, 1.25))
    if heavy is None:
        return None
    w = heavy.width
    xt, xb = w * 0.74, w * 0.26
    return Concept("slash", masked(paths(heavy, P), _cut_band(xt, xb), "s"), "Custom letterform: a heavy %s with one diagonal cut" % a.char,
                   lambda p: contains(heavy, p) and not _in_band(p, xt, xb), [], _box(heavy))


def notch(a, P="{P}"):
    """The regular letter with one cut against its main direction: a light custom detail any letter can carry."""
    w = a.width
    xt, xb = w * 0.3, w * 0.7
    return Concept("notch", masked(paths(a, P), _cut_band(xt, xb), "o"), "Cut letterform: %s at regular weight with one reverse diagonal cut" % a.char,
                   lambda p: contains(a, p) and not _in_band(p, xt, xb), [], _box(a))


def inline(a, P="{P}"):
    """A single heavy letter with its own thin line cut through every stroke."""
    heavy = _heavy(a.char, (2.0, 1.8, 1.6))
    if heavy is None:
        return None
    line = letter(a.char, stroke=GAP, width=heavy.width)
    return Concept("inline", masked(paths(heavy, P), paths(line, "#000"), "n"), "Inline letterform: %s with one cut line through every stroke" % a.char,
                   lambda p: contains(heavy, p) and not contains(line, p), [], _box(heavy))


def split(a, P="{P}"):
    """Modular split: the letter cut in half across its middle, the halves offset by half a module.
    Only for letters with stems on both sides; on round or diagonal letters the halves stop reading."""
    if min(side_ink(a, "left"), side_ink(a, "right")) < 0.7:
        return None
    heavy = _heavy(a.char, (1.5, 1.3, 1.15)) or a
    mid, d = H / 2.0, heavy.stroke * 0.5
    top_mask = "<mask id='mu{U}'><rect x='-50' y='-50' width='200' height='%s' fill='#fff'/></mask>" % _f(mid - GAP / 2 + 50)
    bot_mask = "<mask id='md{U}'><rect x='-50' y='%s' width='200' height='200' fill='#fff'/></mask>" % _f(mid + GAP / 2)
    up, down = heavy.moved(-d), heavy.moved(d)
    svg = top_mask + bot_mask + "<g mask='url(#mu{U})'>%s</g><g mask='url(#md{U})'>%s</g>" % (paths(up, P), paths(down, P))

    def ink(p):
        if p[1] < mid - GAP / 2:
            return contains(up, p)
        return p[1] > mid + GAP / 2 and contains(down, p)
    return Concept("split", svg, "Modular split: %s cut across its middle, the two halves offset by half a module" % a.char,
                   ink, [], _box(up, down))


PAIR = [ligature, spine, weave, interlock, overlap, stack, reveal]
SINGLE = [slash, inline, rotation, split, notch]
MIN_VISIBLE = 0.7   # below this a letter is no longer readable, so the concept is dropped
STRICT = {"weave": 0.85}   # weaves break letters into more pieces, so they must keep more of each


# ---------------------------------------------------------------- initials

def initials(name, limit=3):
    """Usable initials: one per word, plus capitals inside a word like "BrandForge". Skips small words."""
    words = [w for w in re.split(r"[\s\-_/.]+", name.strip()) if w]
    out = []
    for w in words:
        if w.lower() in STOP_WORDS:
            continue
        caps = re.findall(r"[A-Z]", w[1:]) if not w.isupper() else []
        first = re.sub(r"[^A-Za-z]", "", w)[:1]
        if first:
            out.append(first.upper())
            out.extend(caps)
    return [ch for ch in out if letter(ch) is not None][:limit]


def _glyph(ch):
    g = letter(ch)
    g.char = ch
    return g


def concepts(name, letters=None, limit=8):
    """Distinct, readable concepts for the initials, strongest first."""
    chars = [c.upper() for c in (letters or initials(name)) if letter(c.upper()) is not None]
    if not chars:
        raise SystemExit("No letters from A to Z to build a monogram from in %r" % name)
    glyphs = [_glyph(c) for c in chars]
    found = []
    if len(glyphs) >= 2:
        for a, b in [(glyphs[0], glyphs[1]), (glyphs[1], glyphs[0])] if glyphs[0].char != glyphs[1].char else [(glyphs[0], glyphs[1])]:
            for build in PAIR:
                c = build(a, b)
                if c:
                    found.append(c)
        fusible = [c for c in found if c.id in ("ligature", "spine")]
        if fusible:
            found.append(fused_cut(fusible[0]))
        if len(glyphs) == 3:
            c3 = triple(glyphs)
            if c3:
                found.append(c3)
    first = glyphs[0]
    for build in SINGLE:
        found.append(build(first))
    found = [c for c in found if c is not None]
    for c in found:
        c.measure()
    readable = [c for c in found if c.visible >= STRICT.get(c.id, MIN_VISIBLE)]
    readable.sort(key=lambda c: -c.score)
    best, seen = [], set()
    for c in readable:
        if c.id in seen:
            continue  # one of each construction: genuinely different marks, not variations
        seen.add(c.id)
        best.append(c)
    multi = [c for c in best if c.parts and len(set(part[0] for part in c.parts)) > 1]
    single = [c for c in best if c not in multi]
    ordered = multi + single if len(glyphs) > 1 else single
    return ordered[:limit]


def triple(glyphs, P="{P}"):
    """Three letters on shared stems, when each joint really has a stem on both sides."""
    a, b, c = glyphs
    if min(side_ink(a, "right"), side_ink(b, "left"), side_ink(b, "right"), side_ink(c, "left")) < SHARED_EDGE:
        return None
    gb = b.moved(a.width - a.stroke)
    gc = c.moved(a.width + b.width - 2 * a.stroke)
    return Concept("ligature-3", paths(a, P) + paths(gb, P) + paths(gc, P),
                   "Three letter ligature: %s, %s and %s on shared stems" % (a.char, b.char, c.char),
                   lambda p: contains(a, p) or contains(gb, p) or contains(gc, p),
                   [(a.char, lambda p: contains(a, p)), (b.char, lambda p: contains(gb, p)), (c.char, lambda p: contains(gc, p))], _box(a, gb, gc))


# ---------------------------------------------------------------- output

WORDMARKS = [
    {"font": "space-grotesk-700", "case": "upper", "tracking": 0.04},
    {"font": "archivo-800", "case": "upper", "tracking": 0.02},
    {"font": "geist-800", "case": "lower", "tracking": -0.04},
    {"font": "unbounded-700", "case": "upper", "tracking": 0.02},
    {"font": "sora-700", "case": "title", "tracking": -0.02},
    {"font": "chakra-petch-600", "case": "upper", "tracking": 0.06},
]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True, help="the company name")
    ap.add_argument("--initials", help="letters to build from, overriding the ones found in the name, like EX")
    ap.add_argument("--primary", default="#1F2BFF")
    ap.add_argument("--out", help="candidates.json to write")
    ap.add_argument("--list", action="store_true", help="print the concepts and write nothing")
    a = ap.parse_args()
    found = concepts(a.name, list(a.initials) if a.initials else None)
    used = list(a.initials.upper()) if a.initials else initials(a.name)
    print("initials: %s" % " ".join(used))
    if len(used) == 1:
        print("only one initial in the name; for a two letter monogram pass --initials with a second letter that matters,"
              " like the start of the second syllable")
    for i, c in enumerate(found):
        print("S%d  %-11s score %.2f  letters visible %3d%%  ink %2d%%  %s" % (i + 1, c.id, c.score, c.visible * 100, c.density * 100, c.note))
    if a.list:
        return
    style = STYLES["geometric-monogram"]
    cand = {
        "name": a.name,
        "style": style["id"],
        "colors": {"primary": a.primary, "accent": "#0E0E10", "ink": "#0E0E10", "paper": "#FFFFFF"},
        "wordmarks": WORDMARKS,
        "symbols": [c.svg for c in found],
        "symbol_notes": ["%s (score %.2f)" % (c.note, c.score) for c in found],
        "lockups": [{"symbol": 0, "wordmark": 0}, {"symbol": 1, "wordmark": 1}],
    }
    out = a.out or "candidates.json"
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    json.dump(cand, open(out, "w"), indent=1)
    print("wrote %d concepts to %s" % (len(found), out))


if __name__ == "__main__":
    main()
