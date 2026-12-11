#!/usr/bin/env python3
"""The music grid: where the beats, bars, sections and lifts of a track are, so cuts and moves land on them.

  music.py grid FILE [--out FILE.grid.json]
      Beats (tempo may drift), downbeats and bars, sections, the lift into each section, quiet dips and the
      onset strength around every beat. Writes FILE.grid.json next to the track.
  music.py fit FILE --hit 12.4 --length 35 [--at lift|downbeat]
      Where to start the track so the film's main hit (seconds into the film) lands on the biggest lift,
      or on a downbeat, and the film's end lands on a bar line. Prints the offset and the fade.
  music.py snap FILE --times 3.1,6.5,9.0 [--offset 21.4] [--to beat|bar] [--tolerance 0.25]
      Move film times to the nearest beat or bar of the track as it sits in the film (after the offset).

With librosa installed (pip install librosa) the beats come from dynamic programming over the onset
envelope and the sections from clustering beat synchronous timbre and harmony. Without it, a numpy
fallback gives one steady tempo and loudness based sections, which is what source.py used before.
The grid is a measurement: we cannot hear, and the plan says so.
"""
import argparse, json, math, os, subprocess, sys

SR = 22050
HOP = 512


def load(path, sr=SR):
    import numpy as np
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True)
    if r.returncode or not r.stdout:
        sys.exit("cannot read %s" % path)
    return np.frombuffer(r.stdout, dtype=np.float32).copy(), sr


def have_librosa():
    try:
        import librosa  # noqa: F401
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- beats

def _beats_librosa(y, sr):
    import librosa
    import numpy as np
    onset = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP, aggregate=np.median)
    tempo, frames = librosa.beat.beat_track(onset_envelope=onset, sr=sr, hop_length=HOP, tightness=120, trim=False)
    # The onset envelope peaks one analysis hop after the attack; measured on a click track, so take it back.
    beats = librosa.frames_to_time(frames, sr=sr, hop_length=HOP) - HOP / float(sr)
    tempo = float(np.atleast_1d(tempo)[0])
    return beats, onset, tempo


def _beats_numpy(y, sr):
    """One steady tempo from the autocorrelation of spectral flux, and the phase with the most onset energy."""
    import numpy as np
    win = 2048
    n = 1 + (len(y) - win) // HOP
    idx = np.arange(win)[None, :] + HOP * np.arange(n)[:, None]
    w = np.hanning(win).astype(np.float32)
    mag = np.empty((n, win // 2 + 1), np.float32)
    for a in range(0, n, 2000):
        mag[a:a + 2000] = np.abs(np.fft.rfft(y[idx[a:a + 2000]] * w, axis=1))
    lm = np.log1p(10 * mag)
    fl = np.concatenate([[0], np.maximum(0, np.diff(lm, axis=0)).mean(1)])
    fps = sr / HOP
    loc = np.convolve(fl, np.ones(int(fps)) / int(fps), "same")
    on = np.maximum(0, fl - loc)
    best = (0, 120.0)
    for bpm in np.arange(70, 180.01, 0.25):
        s = 0.0
        for k, g in ((1, 1.0), (2, .5), (4, .5)):
            lag = k * 60 / bpm * fps
            f, fr = int(lag), lag - int(lag)
            if f + 1 < len(on):
                s += g * float((on[:-f - 1] * ((1 - fr) * on[f:-1] + fr * on[f + 1:])).mean())
        s *= math.exp(-0.5 * (math.log2(bpm / 122) / 0.7) ** 2)
        best = max(best, (s, float(bpm)))
    bpm = best[1]
    per = 60 / bpm * fps
    ph = max(np.arange(0, per, 1), key=lambda p: on[np.clip((p + per * np.arange(int(len(on) / per) - 1)).astype(int), 0, len(on) - 1)].sum())
    beats = (ph + per * np.arange(int((len(on) - ph) / per))) / fps
    return beats, on, bpm


def _smooth(beats, half=8):
    """Beat times are found on a 23 ms analysis grid, so the gaps alternate between two values. A straight line
    fitted through each beat's 16 neighbours removes that jitter and still follows a tempo that drifts."""
    import numpy as np
    n = len(beats)
    if n < 6:
        return beats
    out = np.empty(n)
    idx = np.arange(n, dtype=float)
    for i in range(n):
        a, b = max(0, i - half), min(n, i + half + 1)
        k, c = np.polyfit(idx[a:b], beats[a:b], 1)
        out[i] = k * i + c
    # A real tempo change shows as a big residual; keep the measured beat there.
    jump = np.abs(out - beats) > 0.06
    out[jump] = beats[jump]
    return out


def _downbeat_phase(y, sr, beats, meter=4):
    """Which beat of every group of `meter` starts the bar: the one with the most low end onset energy."""
    import numpy as np
    if len(beats) < meter * 2:
        return 0
    try:
        import librosa
        S = np.abs(librosa.stft(y, n_fft=2048, hop_length=HOP))
        low = S[: int(200 * 2048 / sr)].sum(0)
    except Exception:
        n = len(y) // HOP
        low = np.array([np.abs(y[i * HOP:(i + 1) * HOP]).sum() for i in range(n)])
    flux = np.maximum(0, np.diff(low, prepend=low[:1]))
    fr = np.clip((beats * sr / HOP).astype(int), 0, len(flux) - 1)
    at = flux[fr]
    return int(max(range(meter), key=lambda p: at[p::meter].mean()))


# ---------------------------------------------------------------- sections and lifts

def _rms_db(y, sr, beats):
    import numpy as np
    edges = np.concatenate([[0.0], beats, [len(y) / sr]])
    out = []
    for a, b in zip(edges[:-1], edges[1:]):
        seg = y[int(a * sr):max(int(b * sr), int(a * sr) + 1)]
        out.append(20 * math.log10(float(np.sqrt((seg ** 2).mean())) + 1e-6))
    return np.array(out)


def _sections(y, sr, beats, bars_per_section=8, meter=4):
    """Section starts in seconds. librosa clusters beat synchronous features; the fallback splits on level changes."""
    import numpy as np
    dur = len(y) / sr
    k = max(2, min(12, int(round(len(beats) / (bars_per_section * meter)))))
    try:
        import librosa
        C = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=HOP)
        M = librosa.feature.mfcc(y=y, sr=sr, hop_length=HOP, n_mfcc=13)
        fr = np.clip((beats * sr / HOP).astype(int), 0, C.shape[1] - 1)
        F = np.vstack([librosa.util.sync(C, fr), librosa.util.sync(M, fr) / 40.0])
        F = librosa.util.normalize(F, axis=0)
        bounds = librosa.segment.agglomerative(F, k)
        idx = sorted(set(int(b) for b in bounds if 0 < b < len(beats)))
        starts = [0.0] + [float(beats[min(i, len(beats) - 1)]) for i in idx]
    except Exception:
        db = _rms_db(y, sr, beats)
        win = meter * 2
        cand = []
        for i in range(win, len(db) - win):
            cand.append((abs(db[i:i + win].mean() - db[i - win:i].mean()), i))
        cand.sort(reverse=True)
        picked = []
        for _, i in cand:
            if all(abs(i - j) >= meter * bars_per_section // 2 for j in picked):
                picked.append(i)
            if len(picked) >= k - 1:
                break
        starts = [0.0] + sorted(float(beats[min(i, len(beats) - 1)]) for i in picked)
    return [s for s in starts if s < dur - 2]


def _lifts(y, sr, starts, window=2.0):
    """The level change into each section start, in dB, from the window before to the window after."""
    import numpy as np

    def level(a, b):
        a, b = max(0.0, a), min(len(y) / sr, b)
        seg = y[int(a * sr):int(b * sr)]
        return 20 * math.log10(float(np.sqrt((seg ** 2).mean())) + 1e-6) if len(seg) else -120.0
    # A section that starts in the first seconds is the music starting, not a lift.
    return [{"at": round(s, 3), "db": round(level(s, s + window) - level(s - window, s), 1)} for s in starts[1:] if s >= window + 0.5]


def _dips(y, sr, step=0.5):
    """Quiet stretches, useful for the turn's silence and for a voice to sit in."""
    import numpy as np
    k = int(sr * step)
    lv = np.array([20 * math.log10(float(np.sqrt((y[i:i + k] ** 2).mean())) + 1e-6) for i in range(0, len(y) - k, k)])
    if not len(lv):
        return []
    thr = float(np.median(lv)) - 9
    out, start = [], None
    for i, v in enumerate(lv):
        if v < thr and start is None:
            start = i
        elif v >= thr and start is not None:
            if (i - start) * step >= 0.5:
                out.append([round(start * step, 2), round(i * step, 2)])
            start = None
    return out


# ---------------------------------------------------------------- the grid

def grid(path, meter=4):
    import numpy as np
    y, sr = load(path)
    if len(y) < sr * 4:
        sys.exit("track too short to measure")
    engine = "librosa" if have_librosa() else "numpy"
    beats, onset, tempo = (_beats_librosa if engine == "librosa" else _beats_numpy)(y, sr)
    beats = _smooth(np.asarray(beats, dtype=float))
    phase = _downbeat_phase(y, sr, beats, meter)
    downbeats = beats[phase::meter]
    starts = _sections(y, sr, beats, meter=meter)
    # Section starts are moved to the nearest downbeat: phrases begin on bar lines.
    if len(downbeats):
        starts = sorted(set([0.0] + [float(downbeats[np.argmin(np.abs(downbeats - s))]) for s in starts[1:]]))
    lifts = _lifts(y, sr, starts)
    biggest = max(lifts, key=lambda l: l["db"]) if lifts else None
    fr = np.clip((beats * sr / HOP).astype(int), 0, len(onset) - 1)
    strength = onset[fr] / (float(np.percentile(onset, 95)) + 1e-9)
    period = np.diff(beats)
    return {
        "file": os.path.basename(path),
        "engine": engine,
        "duration": round(len(y) / sr, 3),
        "tempo": round(float(60.0 / np.median(period)) if len(period) else tempo, 2),
        "tempo_drift": round(float(np.std(60.0 / period)) if len(period) > 2 else 0.0, 2),
        "meter": meter,
        "beats": [round(float(b), 3) for b in beats],
        "beat_strength": [round(float(min(s, 1.5)), 2) for s in strength],
        "downbeats": [round(float(b), 3) for b in downbeats],
        "sections": [round(s, 3) for s in starts],
        "lifts": lifts,
        "biggest_lift": biggest,
        "dips": _dips(y, sr),
    }


def load_grid(path):
    """A track's grid, from its .grid.json when there is one, measured otherwise."""
    g = path if path.endswith(".grid.json") else path + ".grid.json"
    if os.path.exists(g):
        return json.load(open(g))
    return grid(path)


# ---------------------------------------------------------------- fitting the track to the film

def fit(g, hit, length, at="lift"):
    """Track offset so film time `hit` lands on the biggest lift (or a downbeat), ending on a bar line."""
    dur = g["duration"]
    if at == "lift" and g.get("biggest_lift"):
        targets = sorted(g["lifts"], key=lambda l: -l["db"])
        cands = [l["at"] for l in targets[:3]]
    else:
        cands = g["downbeats"]
    best = None
    for target in cands:
        offset = target - hit
        if offset < 0 or offset + length > dur + 0.01:
            continue
        end = offset + length
        bars = g["downbeats"] or g["beats"]
        miss = min(abs(end - b) for b in bars) if bars else 0
        score = miss + 0.02 * abs(offset - g["sections"][0])  # prefer an end on a bar line, then an early start
        if best is None or score < best[0]:
            best = (score, offset, target, miss)
    if best is None:
        return None
    _, offset, target, miss = best
    bars = g["downbeats"] or g["beats"]
    end_bar = min(bars, key=lambda b: abs(b - (offset + length)))
    return {
        "offset": round(offset, 3),
        "hit_lands_on": round(target, 3),
        "end_in_track": round(offset + length, 3),
        "end_off_bar": round(miss, 3),
        # Fade only the tail, from the last bar line inside the film.
        "fade_from_film_s": round(max(0.0, min(end_bar, offset + length) - offset - 2 * 60 / g["tempo"]), 3),
    }


def snap(g, times, offset=0.0, to="beat", tolerance=0.25):
    """Film times moved onto the nearest beat or bar line within tolerance; others are left alone."""
    grid_t = [t - offset for t in (g["downbeats"] if to == "bar" else g["beats"]) if t - offset >= 0]
    out = []
    for t in times:
        near = min(grid_t, key=lambda b: abs(b - t)) if grid_t else t
        moved = abs(near - t) <= tolerance
        out.append({"from": round(t, 3), "to": round(near if moved else t, 3), "moved": moved})
    return out


# ---------------------------------------------------------------- cli

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("grid"); p.add_argument("file"); p.add_argument("--out"); p.add_argument("--meter", type=int, default=4)
    p = sub.add_parser("fit"); p.add_argument("file"); p.add_argument("--hit", type=float, required=True)
    p.add_argument("--length", type=float, required=True); p.add_argument("--at", choices=("lift", "downbeat"), default="lift")
    p = sub.add_parser("snap"); p.add_argument("file"); p.add_argument("--times", required=True); p.add_argument("--offset", type=float, default=0.0)
    p.add_argument("--to", choices=("beat", "bar"), default="beat"); p.add_argument("--tolerance", type=float, default=0.25)
    a = ap.parse_args()
    if a.cmd == "grid":
        g = grid(a.file, a.meter)
        out = a.out or a.file + ".grid.json"
        json.dump(g, open(out, "w"), indent=1)
        lift = g["biggest_lift"]
        print("%s  %s  %.1f bpm (drift %.1f)  %d beats  %d bars  %d sections  biggest lift %s" % (
            g["file"], g["engine"], g["tempo"], g["tempo_drift"], len(g["beats"]), len(g["downbeats"]), len(g["sections"]),
            "+%.1f dB at %.2f s" % (lift["db"], lift["at"]) if lift else "none"))
        print("wrote", out)
    elif a.cmd == "fit":
        r = fit(load_grid(a.file), a.hit, a.length, a.at)
        if not r:
            sys.exit("no start in this track lands the hit and still covers %.1f s; pick a longer track or another hit" % a.length)
        print(json.dumps(r, indent=1))
    else:
        times = [float(t) for t in a.times.split(",") if t.strip()]
        for r in snap(load_grid(a.file), times, a.offset, a.to, a.tolerance):
            print("%7.3f  ->  %7.3f%s" % (r["from"], r["to"], "" if r["moved"] else "   (no beat within tolerance, kept)"))


if __name__ == "__main__":
    main()
