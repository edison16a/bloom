"""Tests for the editing engine: the music grid, captions, the timing plan and the motion check.

    python3 -m unittest discover -s tests        (from the workspace root; needs ffmpeg and numpy)

Every test builds its own known input (a click track at a known tempo, a film with planted faults, words with
known times), so the expected answer is exact rather than taken from the tool itself.
"""
import json, os, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import captions as C  # noqa: E402
import music  # noqa: E402
import timing  # noqa: E402
import motioncheck  # noqa: E402

FFMPEG = shutil.which("ffmpeg")
BPM, FIRST, LOUD_BAR = 110.0, 0.5, 8


def click_track(path, seconds=40.0, sr=44100):
    """Clicks at 110 BPM from 0.5 s, a kick on every downbeat, quiet for 8 bars then loud."""
    import numpy as np
    per = 60.0 / BPM
    y = np.zeros(int(sr * seconds), np.float32)
    t = np.arange(int(sr * 0.05)) / sr
    click = np.sin(2 * np.pi * 2000 * t) * np.exp(-t * 80)
    kick = np.sin(2 * np.pi * 60 * t * (1 - t * 5)) * np.exp(-t * 30)
    loud_from = FIRST + LOUD_BAR * 4 * per
    n, tb = 0, FIRST
    while tb < seconds - 0.1:
        i = int(tb * sr)
        g = 0.25 if tb < loud_from - 0.01 else 0.8
        seg = click * g * (1.0 if n % 4 == 0 else 0.6) + (kick * g * 1.2 if n % 4 == 0 else 0)
        y[i:i + len(seg)] += seg[:len(y) - i]
        tb, n = tb + per, n + 1
    pad = (0.15 * np.sin(2 * np.pi * 220 * np.arange(len(y)) / sr)).astype(np.float32)
    y[int(loud_from * sr):] += pad[int(loud_from * sr):]
    y = (y / np.abs(y).max() * 0.8).astype(np.float32)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-", path], input=y.tobytes(), check=True)
    return loud_from


@unittest.skipIf(not FFMPEG, "ffmpeg is needed")
class MusicGrid(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="grid-")
        cls.path = os.path.join(cls.tmp, "click.wav")
        cls.loud_from = click_track(cls.path)
        cls.g = music.grid(cls.path)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_tempo(self):
        self.assertAlmostEqual(self.g["tempo"], BPM, delta=1.0)

    def test_beats_land_on_the_clicks(self):
        per = 60.0 / BPM
        for b in self.g["beats"][2:20]:
            k = round((b - FIRST) / per)
            self.assertAlmostEqual(b, FIRST + k * per, delta=0.03)

    def test_downbeats_are_the_kicks(self):
        per = 60.0 / BPM
        for d in self.g["downbeats"][1:8]:
            k = round((d - FIRST) / per)
            self.assertEqual(k % 4, 0, d)

    def test_the_lift_is_where_it_gets_loud(self):
        self.assertIsNotNone(self.g["biggest_lift"])
        self.assertAlmostEqual(self.g["biggest_lift"]["at"], self.loud_from, delta=0.3)

    def test_fit_lands_the_hit_on_the_lift(self):
        r = music.fit(self.g, hit=4.0, length=20.0)
        self.assertIsNotNone(r)
        self.assertAlmostEqual(r["offset"] + 4.0, self.g["biggest_lift"]["at"], delta=0.01)

    def test_snap_moves_times_onto_beats(self):
        b = self.g["beats"][10]
        out = music.snap(self.g, [b + 0.08, b + 5.0])
        self.assertTrue(out[0]["moved"])
        self.assertAlmostEqual(out[0]["to"], b, delta=0.001)

    def test_numpy_fallback_still_finds_the_tempo(self):
        keep = music.have_librosa
        music.have_librosa = lambda: False
        try:
            y, sr = music.load(self.path)
            beats, _, tempo = music._beats_numpy(y, sr)
            self.assertAlmostEqual(tempo, BPM, delta=1.5)
        finally:
            music.have_librosa = keep


def words(spec):
    return [{"w": w, "start": a, "end": b} for w, a, b in spec]


class Captions(unittest.TestCase):
    SPEECH = words([("He", 0.57, 0.65), ("hoped", 0.71, 0.97), ("there", 1.01, 1.15), ("would", 1.17, 1.33), ("be", 1.35, 1.45),
                    ("stew", 1.53, 1.85), ("for", 1.89, 2.01), ("dinner,", 2.03, 2.29), ("turnips", 2.63, 3.03), ("and", 3.09, 3.21),
                    ("carrots", 3.25, 3.62), ("and", 3.66, 3.76), ("bruised", 3.8, 4.1), ("potatoes", 4.14, 4.6), ("and", 4.64, 4.72),
                    ("fat", 4.76, 4.96), ("mutton", 5.0, 5.3), ("pieces", 5.34, 5.7), ("to", 5.74, 5.82), ("be", 5.86, 5.94),
                    ("ladled", 5.98, 6.3), ("out.", 6.34, 6.7), ("Then", 7.4, 7.6), ("sauce.", 7.64, 8.1)])

    def test_every_style_meets_its_limits(self):
        for style in C.STYLES:
            caps = C.build(self.SPEECH, style)
            self.assertEqual(C.check(caps, style), [], style)

    def test_no_line_ends_on_a_small_word_when_it_can_be_avoided(self):
        for style in C.STYLES:
            for _, _, text in C.build(self.SPEECH, style):
                for line in text.split("\n"):
                    self.assertNotIn(C._norm(line.split()[-1]), {"the", "to", "and", "a", "of"}, (style, text))

    def test_captions_hand_over_without_overlap_or_flicker(self):
        caps = C.build(self.SPEECH, "landscape")
        for (a1, z1, _), (a2, z2, _) in zip(caps, caps[1:]):
            self.assertLessEqual(z1, a2)
            if a2 - z1 > 0.1:
                continue
            self.assertAlmostEqual(a2 - z1, C.HANDOVER, delta=0.001)

    def test_a_pause_starts_a_new_caption(self):
        caps = C.build(self.SPEECH, "landscape")
        self.assertTrue(any(c[2].startswith("Then") for c in caps))

    def test_banned_characters_are_replaced(self):
        caps = C.build(words([("Fast", 0, 0.3), ("—", 0.32, 0.35), ("really", 0.36, 0.7), ("fast…", 0.72, 1.1)]), "landscape")
        text = " ".join(c[2] for c in caps)
        for ch in ("—", "…"):
            self.assertNotIn(ch, text)

    def test_the_script_fixes_names_and_keeps_times(self):
        heard = words([("we", 0, 0.2), ("built", 0.22, 0.5), ("blue", 0.52, 0.7), ("mesh", 0.72, 1.0), ("today", 1.02, 1.4)])
        fixed = C.apply_script(heard, "We built Bluemesh today")
        self.assertEqual([w["w"] for w in fixed], ["We", "built", "Bluemesh", "today"])
        self.assertEqual((fixed[2]["start"], fixed[2]["end"]), (0.52, 1.0))

    def test_exports(self):
        caps = [[0.0, 1.2, "We built\nBluemesh"]]
        self.assertIn("00:00:00,000 --> 00:00:01,200", C.srt(caps))
        self.assertIn('"We built\\rBluemesh"', C.jsx(caps))


def plan(events, length=35.0, **kw):
    return dict({"fps": 30, "length": length, "events": events}, **kw)


GOOD = [
    {"kind": "line", "t": 0.5, "dur": 1.8, "text": "You have an idea."},
    {"kind": "silence", "t": 2.8, "dur": 0.7},
    {"kind": "settle", "t": 3.6, "dur": 1.4},
    {"kind": "camera", "t": 6.3, "dur": 1.2, "scale": 1.3},
    {"kind": "click", "t": 8.9},
    {"kind": "camera", "t": 9.0, "dur": 1.0, "scale": 1.0},
    {"kind": "push", "t": 11.4, "dur": 0.5},
    {"kind": "line", "t": 12.0, "dur": 2.0, "text": "A logo for your name."},
    {"kind": "panel", "t": 14.6, "dur": 0.7},
    {"kind": "camera", "t": 16.6, "dur": 1.2, "scale": 1.35},
    {"kind": "cut", "t": 20.0},
    {"kind": "line", "t": 21.0, "dur": 2.2, "text": "Bloom your idea into success."},
    {"kind": "logo", "t": 32.6, "dur": 2.4},
]


class TimingPlan(unittest.TestCase):
    def test_a_plan_that_follows_motion_md_passes(self):
        err, _ = timing.check(plan(GOOD))
        self.assertEqual(err, [])

    def test_rules_with_numbers_are_caught(self):
        bad = json.loads(json.dumps(GOOD))
        bad[3]["dur"] = 0.5                       # camera move too fast
        bad[9]["scale"] = 2.0                     # zoomed past 1.6
        bad.append({"kind": "settle", "t": 26.0, "dur": 1.4})   # a second settle
        bad.append({"kind": "camera", "t": 21.5, "dur": 1.2})   # moving under a line
        err, _ = timing.check(plan(bad))
        text = " ".join(err)
        for want in ("lasts 0.50 s", "scales to 2.00", "settles flat 2 times", "moves under line"):
            self.assertIn(want, text)

    def test_one_thing_at_a_time(self):
        ev = [{"kind": "camera", "t": 5.0, "dur": 1.2}, {"kind": "panel", "t": 5.5, "dur": 0.7}]
        err, _ = timing.check(plan(ev, length=30))
        self.assertTrue(any("one thing at a time" in e for e in err))

    def test_snap_lands_moves_on_the_beat(self):
        tmp = tempfile.mkdtemp(prefix="plan-")
        try:
            per = 60.0 / BPM
            beats = [FIRST + k * per for k in range(80)]
            json.dump({"beats": beats, "downbeats": beats[::4]}, open(os.path.join(tmp, "g.grid.json"), "w"))
            p = plan(json.loads(json.dumps(GOOD)), music={"grid": "g.grid.json", "offset": 0.0})
            snapped, moved = timing.snap(p, tmp, tolerance=0.3)
            self.assertTrue(moved)
            for e in snapped["events"]:
                if e["kind"] in timing.MOVES:
                    land = e["t"] + e["dur"]
                    self.assertLess(min(abs(land - b) for b in beats), 0.002, e)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


@unittest.skipIf(not FFMPEG, "ffmpeg is needed")
class MotionCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import numpy as np
        cls.tmp = tempfile.mkdtemp(prefix="motion-")
        cls.path = os.path.join(cls.tmp, "film.mp4")
        fps, W, H = 30, 320, 180
        frames = []
        for i in range(6 * fps):
            t = i / fps
            img = np.full((H, W), 30, np.uint8)
            if t < 5:
                x = 20 + 200 * (1 - (1 - t) ** 3) if t < 1 else 220 if t < 1.8 else 220 - 150 * (t - 1.8) / 0.6 if t < 2.4 else 130
                img[70:110, int(x):int(x) + 40] = 220
                if abs(t - 3.0) < 0.5 / fps:
                    img[:] = 255                  # a one frame flash
                if t >= 4.0:
                    img[20:50, 260:290] = 200     # appears in one frame
            else:
                img[:] = 120
                img[40:140, 40:280] = 10          # a cut to another shot
            frames.append(img)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "%dx%d" % (W, H), "-r", str(fps), "-i", "-",
                        "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "16", cls.path], input=np.stack(frames).tobytes(), check=True)
        cls.r = motioncheck.measure(cls.path)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def at(self, kind):
        return [e["t"] for e in self.r["events"] if e["kind"] == kind]

    def test_the_flash_is_a_glitch(self):
        self.assertTrue(any(abs(t - 3.0) < 0.05 for t in self.at("glitch")))

    def test_the_sudden_square_is_a_pop(self):
        self.assertTrue(any(abs(t - 4.0) < 0.05 for t in self.at("pop")))

    def test_the_linear_move_starts_and_stops_hard(self):
        self.assertTrue(any(abs(t - 1.83) < 0.1 for t in self.at("start")))
        self.assertTrue(any(abs(t - 2.4) < 0.1 for t in self.at("stop")))

    def test_the_eased_entrance_is_left_alone(self):
        self.assertFalse(any(0.2 < t < 1.0 for t in self.at("stop") + self.at("start")))

    def test_the_cut_is_one_cut(self):
        self.assertEqual(len([t for t in self.at("cut") if abs(t - 5.0) < 0.1]), 1)


if __name__ == "__main__":
    unittest.main()
