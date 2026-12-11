#!/usr/bin/env python3
"""Measure the motion of a render frame by frame: buttery means nothing starts or stops suddenly.

  motioncheck.py RENDER [--out work/JOB/motion.json] [--hold 4] [--quiet]

Every frame is compared with the one before it, at low resolution in grey. From that:
  glitch    a single frame that differs and snaps back: a flash, a missing layer, a bad frame. Fails.
  pop       something appears or vanishes within one frame while the picture around it is still.
  stop      a move that ends dead instead of easing out.
  start     a move that begins at full speed instead of easing in.
  hold      the picture does not change at all for longer than --hold seconds.
  cut       a change of most of the frame in one frame; counted, never a problem in itself.
Pops, stops and starts are reported with their time so the frames can be looked at; a hard cut on the beat
or a deliberate snap can be right. We judge by measurement and by looking, never by measurement alone.
"""
import argparse, json, subprocess, sys

W, H = 160, 90
STILL = 0.0015     # mean change per frame below this is no motion (compression noise sits under it)
CUT_AREA = 0.18    # a cut changes more than this share of the frame at once (dark to dark cuts change less)


def frames(path):
    import numpy as np
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate",
                            "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip()
    num, _, den = probe.partition("/")
    fps = float(num) / float(den or 1) if num else 30.0
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", "scale=%d:%d,format=gray" % (W, H), "-f", "rawvideo", "-"],
                         capture_output=True).stdout
    f = np.frombuffer(raw, dtype=np.uint8).reshape(-1, H, W).astype(np.float32) / 255.0
    return f, fps


def measure(path, hold=4.0):
    import numpy as np
    f, fps = frames(path)
    n = len(f)
    if n < 3:
        sys.exit("too few frames to measure")
    diff = np.abs(np.diff(f, axis=0))                  # diff[i] is frame i+1 against frame i
    d = np.concatenate([[0.0], diff.mean(axis=(1, 2))])
    area = np.concatenate([[0.0], (diff > 12 / 255.0).mean(axis=(1, 2))])
    events = []

    def add(kind, i, **kw):
        events.append({"kind": kind, "frame": int(i), "t": round(i / fps, 3), **kw})

    cuts = set()
    for i in range(1, n):
        if area[i] > CUT_AREA and d[i] > 0.04:
            # A whole frame that changes and snaps straight back is a flash, not a cut.
            if i + 1 < n and float(np.abs(f[i + 1] - f[i - 1]).mean()) < 0.3 * d[i]:
                add("glitch", i, change=round(float(d[i]), 4))
                cuts.update((i, i + 1))
                continue
            if i not in cuts:
                if i - 1 not in cuts:      # a wipe or push changes many frames in a row: one transition
                    add("cut", i)
                cuts.add(i)
    for i in range(1, n - 1):
        if i in cuts or (i + 1) in cuts:
            continue
        back = float(np.abs(f[i + 1] - f[i - 1]).mean())
        # A frame unlike both neighbours, while the neighbours are like each other: a one frame glitch.
        if area[i] > 0.01 and d[i] > 4 * STILL and back < 0.3 * d[i] and d[i + 1] > 0.6 * d[i]:
            add("glitch", i, change=round(float(d[i]), 4))
            continue
        before = d[max(1, i - 3):i].mean() if i > 1 else 0.0
        after = d[i + 1:i + 4].mean()
        if 0.003 < area[i] <= CUT_AREA and d[i] > 3 * STILL and before < STILL and after < 0.25 * d[i]:
            add("pop", i, area=round(float(area[i]), 3))
    # Starts and stops: compare a frame's motion with the motion just before and after it.
    for i in range(3, n - 3):
        if any(j in cuts for j in range(i - 2, i + 3)):
            continue
        prev = d[i - 2:i].mean()
        nxt = d[i + 1:i + 3].mean()
        if prev > 3 * STILL and d[i] > 3 * STILL and nxt < STILL and d[i] > 0.5 * prev:
            add("stop", i, speed=round(float(d[i]), 4))
        if nxt > 3 * STILL and d[i] > 3 * STILL and prev < STILL and d[i] > 0.5 * nxt:
            add("start", i, speed=round(float(d[i]), 4))
    # Holds: runs of frames with no change at all.
    run = 0
    for i in range(1, n + 1):
        if i < n and d[i] < STILL * 0.5:
            run += 1
        else:
            if run / fps > hold:
                add("hold", i - run, seconds=round(run / fps, 2))
            run = 0
    moving = d[d > STILL]
    return {"file": path, "fps": round(fps, 3), "frames": n, "seconds": round(n / fps, 2),
            "moving_share": round(float(len(moving)) / max(1, n - 1), 3),
            "counts": {k: sum(1 for e in events if e["kind"] == k) for k in ("cut", "glitch", "pop", "stop", "start", "hold")},
            "events": sorted(events, key=lambda e: e["frame"])}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("render"); ap.add_argument("--out"); ap.add_argument("--hold", type=float, default=4.0)
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    r = measure(a.render, a.hold)
    if a.out:
        json.dump(r, open(a.out, "w"), indent=1)
    c = r["counts"]
    print("%s  %.1f s at %.0f fps  moving %d%% of frames  cuts %d  glitches %d  pops %d  hard stops %d  hard starts %d  holds %d" % (
        a.render, r["seconds"], r["fps"], r["moving_share"] * 100, c["cut"], c["glitch"], c["pop"], c["stop"], c["start"], c["hold"]))
    if not a.quiet:
        for e in r["events"]:
            if e["kind"] != "cut":
                extra = ", ".join("%s %s" % (k, v) for k, v in e.items() if k not in ("kind", "frame", "t"))
                print("  %-6s %7.2f s  frame %d%s" % (e["kind"], e["t"], e["frame"], "  (" + extra + ")" if extra else ""))
    if c["glitch"]:
        print("FAIL %d one frame glitch(es): look at those frames" % c["glitch"])
        sys.exit(1)
    print("PASS (look at any pop, stop or start above)")


if __name__ == "__main__":
    main()
