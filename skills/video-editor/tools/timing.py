#!/usr/bin/env python3
"""Animation timing for product films: check a beat plan against motion.md, and land the moves on the music.

  timing.py check work/JOB/plan.json
      Every rule from launch-video/references/motion.md and structure.md that has a number: move lengths, the
      rest after a move, one thing moving at a time, how long a line stays and the gap after it, the event
      count, the words on screen, the turn's silence, the ending, and (with a music grid) moves landing on
      the beat.
  timing.py snap work/JOB/plan.json [--out work/JOB/plan.snapped.json] [--tolerance 0.3]
      Moves each move so it lands on the nearest beat and each cut onto the nearest bar line, when that is
      within the tolerance and keeps the rests. Then checks the result. Cuts go to the nearest beat, or to the
      nearest bar line when the plan says "cut_on": "bar" (window films cut on the bar, sentence films on the beat).

plan.json:
  {"fps": 30, "length": 35, "cut_on": "beat",
   "music": {"grid": "work/JOB/assets/music/track.mp3.grid.json", "offset": 21.4},   (optional; see tools/music.py)
   "events": [
     {"kind": "line", "t": 0.5, "dur": 1.6, "text": "You have an idea."},
     {"kind": "silence", "t": 3.6, "dur": 0.7},
     {"kind": "settle", "t": 8.4, "dur": 1.4},
     {"kind": "camera", "t": 10.9, "dur": 1.2, "scale": 1.3},
     {"kind": "pointer", "t": 12.4, "dur": 0.9},
     {"kind": "click", "t": 13.3},
     {"kind": "panel", "t": 14.0, "dur": 0.7},
     {"kind": "push", "t": 17.0, "dur": 0.5},
     {"kind": "cut", "t": 24.0},
     {"kind": "logo", "t": 32.6, "dur": 2.4}]}

Kinds: line (text on screen), settle (the window's first arrival), camera (a move in or back), panel (a panel
arriving), pointer, click, push (scene change with motion blur), cut, leave, silence (the turn), logo (the end).
"""
import argparse, json, os, sys

# The numbers, from motion.md and structure.md.
LEN = {"settle": (1.2, 1.6), "camera": (1.0, 1.4), "panel": (0.6, 0.8), "pointer": (0.8, 1.0), "push": (0.4, 0.6),
       "leave": (0.2, 0.35), "line": (1.4, 2.5), "silence": (0.4, 1.5), "logo": (1.5, 2.5)}
MOVES = {"settle", "camera", "panel", "pointer", "push", "leave"}   # things that move the picture
PICTURE = MOVES | {"line", "cut", "click", "logo"}                  # picture events, for the count
REST = 1.2            # after a window or camera move, at least this before anything else happens
LINE_GAP = 0.5        # nothing after a line for at least this long
MAX_SCALE = 1.6
FILM = (20.0, 75.0)
EVENTS_PER_35 = (9, 14)
WORDS_PER_35 = (25, 45)
WORDS_PER_LINE = (3, 7)


def _end(e):
    return e["t"] + e.get("dur", 0.0)


def _grid(plan, base):
    m = plan.get("music") or {}
    if not m.get("grid"):
        return None, 0.0
    path = m["grid"] if os.path.isabs(m["grid"]) else os.path.join(base, m["grid"])
    if not os.path.exists(path) and os.path.exists(m["grid"]):
        path = m["grid"]
    return json.load(open(path)), float(m.get("offset", 0.0))


def check(plan, base="."):
    """Returns (errors, notes). Errors break a rule with a number; notes are worth a look."""
    fps = plan.get("fps", 30)
    L = float(plan["length"])
    ev = sorted(plan["events"], key=lambda e: e["t"])
    err, note = [], []

    def at(e):
        return "%s at %.2f s" % (e["kind"], e["t"])

    if not FILM[0] <= L <= FILM[1]:
        err.append("film is %.1f s; launch films run %d to %d s" % (L, FILM[0], FILM[1]))
    for e in ev:
        lo_hi = LEN.get(e["kind"])
        if lo_hi and "dur" in e and not (lo_hi[0] - 0.01 <= e["dur"] <= lo_hi[1] + 0.01):
            err.append("%s lasts %.2f s; wanted %.1f to %.1f s" % (at(e), e["dur"], lo_hi[0], lo_hi[1]))
        if e["kind"] == "camera" and e.get("scale", 1.0) > MAX_SCALE:
            err.append("%s scales to %.2f; never past %.1f, crop the capture tighter instead" % (at(e), e["scale"], MAX_SCALE))
        if e["kind"] == "line":
            n = len(e.get("text", "").split())
            if n and not WORDS_PER_LINE[0] <= n <= WORDS_PER_LINE[1]:
                (note if n < WORDS_PER_LINE[0] else err).append("%s has %d words; lines carry %d to %d" % (at(e), n, *WORDS_PER_LINE))
        if _end(e) > L + 0.01:
            err.append("%s runs past the end of the film" % at(e))
    settles = [e for e in ev if e["kind"] == "settle"]
    if len(settles) > 1:
        err.append("the window settles flat %d times; once per film" % len(settles))
    pushes = [e for e in ev if e["kind"] == "push"]
    if len(pushes) > 2:
        err.append("%d push transitions; once or twice in a film" % len(pushes))
    # One thing moves at a time.
    moves = [e for e in ev if e["kind"] in MOVES]
    for a, b in zip(moves, moves[1:]):
        if b["t"] < _end(a) - 0.02 and not (a["kind"] == "camera" and b["kind"] == "pointer"):
            err.append("%s starts while %s is still moving; one thing at a time" % (at(b), at(a)))
    # Rest after a window or camera move.
    for i, e in enumerate(ev):
        if e["kind"] in ("settle", "camera"):
            nxt = next((x for x in ev[i + 1:] if x["kind"] in PICTURE and x["kind"] != "click"), None)
            if nxt and nxt["t"] - _end(e) < REST - 0.02:
                err.append("only %.2f s rest after %s before %s; at least %.1f s" % (nxt["t"] - _end(e), at(e), at(nxt), REST))
    # Lines: read in peace, then nothing for a moment.
    lines = [e for e in ev if e["kind"] == "line"]
    for ln in lines:
        nxt = next((x for x in ev if x["t"] > ln["t"] + 0.01 and x["kind"] in PICTURE and x["kind"] != "click"), None)
        if nxt and nxt["t"] - _end(ln) < LINE_GAP - 0.02 and nxt["kind"] not in ("cut",):
            err.append("%s follows %s after %.2f s; leave %.1f s" % (at(nxt), at(ln), nxt["t"] - _end(ln), LINE_GAP))
        for c in (x for x in ev if x["kind"] == "camera"):
            if c["t"] < _end(ln) and _end(c) > ln["t"]:
                err.append("%s moves under %s; never hold a moving camera under a line that has to be read" % (at(c), at(ln)))
    # Counts, scaled to the film's length.
    k = L / 35.0
    n = sum(1 for e in ev if e["kind"] in PICTURE)
    if not EVENTS_PER_35[0] * k - 0.5 <= n <= EVENTS_PER_35[1] * k + 0.5:
        (err if n > EVENTS_PER_35[1] * k else note).append(
            "%d picture events in %.0f s; a 35 s film has %d to %d" % (n, L, *EVENTS_PER_35))
    words = sum(len(e.get("text", "").split()) for e in lines)
    if words and not WORDS_PER_35[0] * k - 1 <= words <= WORDS_PER_35[1] * k + 1:
        (err if words > WORDS_PER_35[1] * k else note).append(
            "%d words on screen; a 35 s film has %d to %d, more means the words do the product's job" % (words, *WORDS_PER_35))
    # The ending.
    logos = [e for e in ev if e["kind"] == "logo"]
    if logos:
        lg = logos[-1]
        if abs(_end(lg) - L) > 0.1:
            note.append("the logo hold ends %.2f s before the film does" % (L - _end(lg)))
        if any(x["t"] > lg["t"] + 0.01 and x["kind"] in MOVES for x in ev):
            err.append("something moves after the logo; the logo ends the film")
    # Landing on the music.
    grid, offset = _grid(plan, base)
    if grid:
        beats = [b - offset for b in grid["beats"] if b - offset > -0.1]
        bars = [b - offset for b in grid["downbeats"] if b - offset > -0.1]
        tol = 1.5 / fps
        for e in ev:
            if e["kind"] in MOVES and beats:
                land = _end(e)
                miss = min(abs(land - b) for b in beats)
                if miss > tol:
                    note.append("%s lands %.2f s off the beat; `snap` moves it" % (at(e), miss))
            if e["kind"] == "cut":
                # Sentence films cut on every beat or second beat, window films on the bar (motion.md).
                lines_ = bars if plan.get("cut_on") == "bar" else beats
                miss = min(abs(e["t"] - b) for b in lines_) if lines_ else 0
                if miss > tol:
                    note.append("%s is %.2f s off the %s; `snap` moves it" % (at(e), miss, "bar line" if plan.get("cut_on") == "bar" else "beat"))
    return err, note


def snap(plan, base=".", tolerance=0.3):
    """Each move lands on its nearest beat and each cut sits on a beat (or bar), if that keeps the order and the rests."""
    grid, offset = _grid(plan, base)
    if not grid:
        sys.exit("snap needs music.grid in the plan (tools/music.py grid TRACK)")
    beats = [b - offset for b in grid["beats"] if b - offset >= 0]
    bars = [b - offset for b in grid["downbeats"] if b - offset >= 0]
    out = json.loads(json.dumps(plan))
    ev = sorted(out["events"], key=lambda e: e["t"])
    moved = []
    for i, e in enumerate(ev):
        if e["kind"] in MOVES:
            target = min(beats, key=lambda b: abs(b - _end(e))) - e.get("dur", 0.0)
        elif e["kind"] == "cut":
            target = min(bars if plan.get("cut_on") == "bar" else beats, key=lambda b: abs(b - e["t"]))
        else:
            continue
        shift = target - e["t"]
        if abs(shift) > tolerance or abs(shift) < 1e-3:
            continue
        prev_end = max((_end(x) for x in ev[:i] if x["kind"] in MOVES), default=0.0)
        if target < prev_end - 1e-3 and e["kind"] in MOVES:
            continue  # would overlap the move before it
        # Text and clicks that belong to this move travel with it.
        for x in ev[i + 1:]:
            if x["kind"] in ("click", "line") and abs(x["t"] - _end(e)) < 0.6:
                x["t"] = round(x["t"] + shift, 3)
        moved.append((e["kind"], e["t"], round(target, 3)))
        e["t"] = round(target, 3)
    out["events"] = sorted(ev, key=lambda e: e["t"])
    return out, moved


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check"); p.add_argument("plan")
    p = sub.add_parser("snap"); p.add_argument("plan"); p.add_argument("--out"); p.add_argument("--tolerance", type=float, default=0.3)
    a = ap.parse_args()
    plan = json.load(open(a.plan))
    base = os.path.dirname(os.path.abspath(a.plan))
    if a.cmd == "snap":
        plan, moved = snap(plan, base, a.tolerance)
        out = a.out or os.path.splitext(a.plan)[0] + ".snapped.json"
        json.dump(plan, open(out, "w"), indent=1)
        for kind, t0, t1 in moved:
            print("  %-8s %6.2f  ->  %6.2f" % (kind, t0, t1))
        print("moved %d events; wrote %s" % (len(moved), out))
    err, note = check(plan, base)
    for e in err:
        print("FAIL", e)
    for n in note:
        print("note", n)
    print("PASS" if not err else "%d problem(s)" % len(err))
    sys.exit(1 if err else 0)


if __name__ == "__main__":
    main()
