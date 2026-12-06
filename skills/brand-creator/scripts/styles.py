"""The logo styles the brand creator can work in. One registry, read by every script.

A style steers what the symbol candidates are made of. The agent records it as "style" in
candidates.json, options.json and brand.json. The builder checks the symbol against the style's
rules, and the options sheet and brand board show which style a logo was made in.

"auto" keeps the default behavior: the agent explores the research led mix of ideas.
"""

STYLES = {
    "auto": {
        "id": "auto",
        "name": "Let the research decide",
        "description": "A mix of designed initials, abstract geometry and simple marks, chosen from the research.",
        "rules": [],
    },
    "letterform": {
        "id": "letterform",
        "name": "Designed initial",
        "description": "One initial built as an object: cut, folded or made from parts, never typed in a font.",
        "rules": [],
    },
    "geometric": {
        "id": "geometric",
        "name": "Abstract geometry",
        "description": "One to three flat shapes with a single geometric idea, like a cut disc or an offset tile.",
        "rules": [],
    },
    "wordmark": {
        "id": "wordmark",
        "name": "Wordmark only",
        "description": "The name set tight and heavy with at most one custom detail. The symbol is kept for the app icon.",
        "rules": [],
    },
    "geometric-monogram": {
        "id": "geometric-monogram",
        "name": "Geometric Monogram",
        "description": "Custom-built letterforms, interlocking initials, angular geometry, and clever negative space.",
        # Sharp, straight edged construction: no curves, no round primitives.
        "rules": ["no-curves", "no-round-shapes", "letter-built"],
    },
}

DEFAULT = "auto"


def get(style_id):
    """The style for an id, or exit with the list of known ids."""
    sid = (style_id or DEFAULT).strip().lower()
    if sid not in STYLES:
        raise SystemExit("Unknown style %r. Styles: %s" % (style_id, ", ".join(STYLES)))
    return STYLES[sid]
