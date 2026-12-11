#!/usr/bin/env python3
"""Captions from speech: word timings, then caption groups that follow look.md and vertical.md.

  captions.py transcribe FILE --out work/JOB/words.json [--engine auto|whisperx|whispercpp] [--model small]
                         [--language en] [--diarize]
      Word level timings. whisperX (pip install whisperx) aligns every word to the audio with a phoneme model,
      which gives tight word boundaries; --diarize also labels who speaks (needs HF_TOKEN for pyannote).
      Without whisperX, whisper.cpp (whisper-cli) gives word timings from its own timestamps.
  captions.py build work/JOB/words.json --out work/JOB/caps.json [--style landscape|vertical] [--script script.txt]
                    [--srt work/JOB/caps.srt] [--jsx work/JOB/ec/caps.jsx]
      Caption groups as [[in, out, text], ...], the exact input of kit.jsx captions(CAPS, ...). --script corrects
      the spelling of names the recogniser gets wrong, keeping its timings. --srt and --jsx write the same groups
      as SubRip and as a `var CAPS = [...]` file for the EffectCraft build.
  captions.py check work/JOB/caps.json [--style landscape|vertical]
      Checks reading speed, length, gaps and banned characters.

Words are grouped the way a person reads. A phrase ends at every pause of 0.35 s or more, at the end of a
sentence and when the speaker changes. A phrase too long for one caption is cut where the total cost is lowest:
no lone words, no caption or line ending on a small word like "the", a preference for breaking after a comma,
and captions as full as the style allows. Never more than two lines, and each caption stays up long enough to
read and hands over to the next without a flicker.
"""
import argparse, difflib, json, os, re, shutil, subprocess, sys, tempfile

STYLES = {
    # cps is a comfortable reading speed; a caption is flagged only past 1.25 times it (about 21 a second,
    # the most adults can read). Fast speech can pass it however the words are grouped.
    # look.md: 34 px medium white at the bottom, one or two lines. vertical.md: 54 to 60 px, one or two lines.
    "landscape": {"line": 42, "lines": 2, "min": 0.8, "max": 3.2, "cps": 17.0},
    "vertical": {"line": 24, "lines": 2, "min": 0.7, "max": 2.4, "cps": 17.0},
}
PAUSE = 0.35          # a breath of this length starts a new caption
JOIN = 0.25           # gaps shorter than this are closed, so captions hand over without a blank frame
HANDOVER = 0.04       # the gap left between two captions that hand over
TAIL = 0.2            # how long a caption stays after its last word when nothing follows soon
WEAK = {"a", "an", "the", "and", "or", "but", "to", "of", "in", "on", "at", "for", "with", "from", "by", "as",
        "is", "it", "we", "i", "you", "our", "my", "your", "his", "her", "their", "its", "that", "this", "so", "if", "be"}
# look.md: none of these on screen. Each is replaced by what a person would write instead.
BANNED = {"—": ", ", "–": ", ", "--": ", ", "…": ".", "·": " ", "•": " ", "→": " ",
          "←": " ", "●": " ", "✓": "", "✔": ""}


# ---------------------------------------------------------------- transcription

def _wav16(path, td):
    w = os.path.join(td, "a.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-ac", "1", "-ar", "16000", w], check=True)
    return w


def have_whisperx():
    try:
        import whisperx  # noqa: F401
        return True
    except Exception:
        return False


def _nltk_punkt():
    """whisperX splits sentences with NLTK's punkt tables before aligning; fetch them once when missing."""
    try:
        import nltk
        try:
            nltk.data.find("tokenizers/punkt_tab")
        except LookupError:
            nltk.download("punkt_tab", quiet=True)
    except Exception:
        pass


def _whisperx(path, model, language, diarize):
    import whisperx
    _nltk_punkt()
    device = "cuda" if _cuda() else "cpu"
    audio = whisperx.load_audio(path)
    asr = whisperx.load_model(model, device, compute_type="float16" if device == "cuda" else "int8", language=language)
    result = asr.transcribe(audio, batch_size=8 if device == "cpu" else 16)
    lang = result.get("language") or language or "en"
    align, meta = whisperx.load_align_model(language_code=lang, device=device)
    result = whisperx.align(result["segments"], align, meta, audio, device, return_char_alignments=False)
    if diarize:
        token = os.environ.get("HF_TOKEN")
        if not token:
            print("  --diarize needs HF_TOKEN (a Hugging Face token with the pyannote terms accepted); skipped", file=sys.stderr)
        else:
            from whisperx.diarize import DiarizationPipeline
            result = whisperx.assign_word_speakers(DiarizationPipeline(use_auth_token=token, device=device)(audio), result)
    words = []
    for seg in result["segments"]:
        for w in seg.get("words", []):
            words.append({"w": w.get("word", "").strip(), "start": w.get("start"), "end": w.get("end"),
                          **({"speaker": w["speaker"]} if w.get("speaker") else {})})
    return _fill_times(words), lang


def _cuda():
    try:
        import torch
        return torch.cuda.is_available()
    except Exception:
        return False


WHISPER_MODELS = [os.environ.get("VO_WHISPER_MODEL", ""),
                  os.path.expanduser("~/.config/atticus/whisper/ggml-large-v3-turbo-q5_0.bin"),
                  os.path.expanduser("~/.cache/openwhispr/whisper-models/ggml-small.bin"),
                  os.path.join(os.path.dirname(os.path.abspath(__file__)), "voice/models/ggml-small.en.bin")]


def _whispercpp(path, language):
    if not shutil.which("whisper-cli"):
        sys.exit("no speech engine: pip install whisperx, or brew install whisper-cpp")
    model = next((m for m in WHISPER_MODELS if m and os.path.exists(m)), None)
    if not model:
        sys.exit("whisper-cli has no model; set VO_WHISPER_MODEL or run tools/voice/setup.sh")
    with tempfile.TemporaryDirectory() as td:
        w = _wav16(path, td)
        subprocess.run(["whisper-cli", "-m", model, "-f", w, "-oj", "-of", os.path.join(td, "t"), "-np", "-l", language or "en",
                        "-ml", "1", "-sow"], capture_output=True, check=True)
        j = json.load(open(os.path.join(td, "t.json")))
    words = []
    for s in j.get("transcription", []):
        t = s["text"].strip()
        if not t:
            continue
        a, b = s["offsets"]["from"] / 1000.0, s["offsets"]["to"] / 1000.0
        if t[:1] in ",.!?;:" and words:
            words[-1]["w"] += t
            continue
        words.append({"w": t, "start": a, "end": b})
    return words, language or "en"


def _fill_times(words):
    """whisperX cannot align some tokens (numbers, symbols): spread them between their timed neighbours."""
    out = [dict(w) for w in words if w["w"]]
    for i, w in enumerate(out):
        if w.get("start") is None or w.get("end") is None:
            prev = next((out[j]["end"] for j in range(i - 1, -1, -1) if out[j].get("end") is not None), 0.0)
            nxt = next((out[j]["start"] for j in range(i + 1, len(out)) if out[j].get("start") is not None), prev + 0.3)
            w["start"], w["end"] = prev, max(prev + 0.05, nxt)
    return out


def transcribe(path, engine="auto", model="small", language=None, diarize=False):
    if engine == "whisperx" or (engine == "auto" and have_whisperx()):
        words, lang = _whisperx(path, model, language, diarize)
        used = "whisperx"
    else:
        words, lang = _whispercpp(path, language)
        used = "whisper.cpp"
    return {"source": os.path.basename(path), "engine": used, "language": lang,
            "words": [{**w, "start": round(w["start"], 3), "end": round(w["end"], 3)} for w in words]}


# ---------------------------------------------------------------- spelling from the script

def _norm(t):
    return re.sub(r"[^a-z0-9']", "", t.lower())


def apply_script(words, script_text):
    """Where the recogniser heard a name wrong, use the script's spelling and keep the recogniser's timing.
    When one written word was heard as several (or the other way round) they share the heard time span."""
    said = [_norm(w["w"]) for w in words]
    written = script_text.split()
    want = [_norm(t) for t in written]
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, said, want, autojunk=False).get_opcodes():
        heard = words[i1:i2]
        if op == "delete":
            out.extend(dict(w) for w in heard)          # said but not in the script: keep what was said
        elif op == "insert":
            continue                                    # in the script but not said: nothing to time it by
        elif i2 - i1 == j2 - j1:
            out.extend(dict(w, w=written[j1 + k]) for k, w in enumerate(heard))
        else:
            a, b, n = heard[0]["start"], heard[-1]["end"], j2 - j1
            spk = {"speaker": heard[0]["speaker"]} if heard[0].get("speaker") else {}
            out.extend({"w": written[j1 + k], "start": round(a + (b - a) * k / n, 3), "end": round(a + (b - a) * (k + 1) / n, 3), **spk}
                       for k in range(n))
    return out


# ---------------------------------------------------------------- grouping

def clean(text):
    for k, v in BANNED.items():
        text = text.replace(k, v)
    text = re.sub(r"\s+,", ",", text)
    return re.sub(r"\s{2,}", " ", text).strip(" ,")


def _lines(words, style):
    """Split a caption's words into one or two lines: balanced, and not ending a line on a small word."""
    text = " ".join(words)
    if len(text) <= style["line"] or style["lines"] == 1:
        return [text]
    best = None
    for k in range(1, len(words)):
        a, b = " ".join(words[:k]), " ".join(words[k:])
        if len(a) > style["line"] or len(b) > style["line"]:
            continue
        cost = abs(len(a) - len(b)) + (40 if _norm(words[k - 1]) in WEAK else 0) - (12 if words[k - 1][-1:] in ",.;:?!" else 0)
        if best is None or cost < best[0]:
            best = (cost, [a, b])
    return best[1] if best else [text]


def _phrases(words):
    """Natural units first: a new phrase at every pause, sentence end and change of speaker."""
    out, cur = [], []
    for w in words:
        if cur and (w["start"] - cur[-1]["end"] >= PAUSE or (cur[-1]["w"][-1:] in ".?!" and len(cur) >= 2)
                    or w.get("speaker") != cur[-1].get("speaker")):
            out.append(cur)
            cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return out


def _chunk_cost(chunk, st):
    """How bad a caption made of these words is, or None when it breaks a hard limit."""
    text = " ".join(w["w"] for w in chunk)
    dur = chunk[-1]["end"] - chunk[0]["start"]
    if len(text) > st["line"] * st["lines"] or (dur > st["max"] and len(chunk) > 1):
        return None
    last = chunk[-1]["w"]
    cost = 0.0
    if len(chunk) == 1:
        cost += 60                      # a lone word reads as a stutter
    if _norm(last) in WEAK:
        cost += 45                      # never end on "the", "to", "and" when it can be helped
    if last[-1:] in ",;:":
        cost -= 15                      # a comma is a natural place to break
    fill = len(text) / float(st["line"] * st["lines"])
    cost += 20 * (1 - fill) ** 2        # prefer fuller captions, so there are fewer changes
    return cost


def _split(phrase, st):
    """Cut a phrase into captions with the lowest total cost (dynamic programming over break points)."""
    n = len(phrase)
    best = [0.0] + [None] * n
    back = [0] * (n + 1)
    for j in range(1, n + 1):
        for i in range(max(0, j - 40), j):
            if best[i] is None:
                continue
            c = _chunk_cost(phrase[i:j], st)
            if c is None:
                continue
            if best[j] is None or best[i] + c < best[j]:
                best[j], back[j] = best[i] + c, i
        if best[j] is None:               # a single word longer than a caption: let it stand alone
            best[j], back[j] = (best[j - 1] or 0.0) + 100, j - 1
    cuts, j = [], n
    while j > 0:
        cuts.append((back[j], j))
        j = back[j]
    return [phrase[a:b] for a, b in reversed(cuts)]


def build(words, style="landscape"):
    st = STYLES[style]
    groups = [g for ph in _phrases(words) for g in _split(ph, st)]
    caps = []
    for gi, g in enumerate(groups):
        a, z = g[0]["start"], g[-1]["end"] + TAIL
        nxt = groups[gi + 1][0]["start"] if gi + 1 < len(groups) else None
        if nxt is not None:
            if nxt - g[-1]["end"] < JOIN:
                z = nxt - HANDOVER           # hand over without a blank
            z = min(z, nxt - HANDOVER)
        if z - a < st["min"]:
            z = a + st["min"] if nxt is None else min(a + st["min"], nxt - HANDOVER)
        text = "\n".join(clean(l) for l in _lines([x["w"] for x in g], st))
        caps.append([round(a, 3), round(z, 3), text])
    return caps


# ---------------------------------------------------------------- checks and export

def check(caps, style="landscape"):
    st = STYLES[style]
    bad = []
    for i, (a, z, t) in enumerate(caps):
        lines = t.split("\n")
        chars = len(t.replace("\n", " "))
        if z <= a:
            bad.append("caption %d ends before it starts" % (i + 1))
        if len(lines) > st["lines"]:
            bad.append("caption %d has %d lines" % (i + 1, len(lines)))
        if any(len(l) > st["line"] + 4 for l in lines):
            bad.append("caption %d has a line over %d characters" % (i + 1, st["line"]))
        if z - a > 0 and chars / (z - a) > st["cps"] * 1.25:
            bad.append("caption %d asks for %.0f characters a second" % (i + 1, chars / (z - a)))
        for k in BANNED:
            if k in t:
                bad.append("caption %d has a banned character %r" % (i + 1, k))
        if i and a < caps[i - 1][1] - 0.001:
            bad.append("caption %d starts before caption %d ends" % (i + 1, i))
    return bad


def srt(caps):
    def ts(s):
        ms = int(round(s * 1000))
        return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)
    return "\n".join("%d\n%s --> %s\n%s\n" % (i + 1, ts(a), ts(z), t) for i, (a, z, t) in enumerate(caps))


def jsx(caps):
    """A `var CAPS` for kit.jsx captions(). After Effects style text breaks lines on \\r."""
    rows = ",\n  ".join("[%s, %s, %s]" % (a, z, json.dumps(t.replace("\n", "\r"))) for a, z, t in caps)
    return "// Made by tools/captions.py. Load before build.jsx calls captions(CAPS, ...).\nvar CAPS = [\n  %s\n];\n" % rows


# ---------------------------------------------------------------- cli

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("transcribe"); p.add_argument("file"); p.add_argument("--out", required=True)
    p.add_argument("--engine", choices=("auto", "whisperx", "whispercpp"), default="auto"); p.add_argument("--model", default="small")
    p.add_argument("--language"); p.add_argument("--diarize", action="store_true")
    p = sub.add_parser("build"); p.add_argument("words"); p.add_argument("--out", required=True)
    p.add_argument("--style", choices=tuple(STYLES), default="landscape"); p.add_argument("--script")
    p.add_argument("--srt"); p.add_argument("--jsx")
    p = sub.add_parser("check"); p.add_argument("caps"); p.add_argument("--style", choices=tuple(STYLES), default="landscape")
    a = ap.parse_args()
    if a.cmd == "transcribe":
        r = transcribe(a.file, a.engine, a.model, a.language, a.diarize)
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        json.dump(r, open(a.out, "w"), indent=1)
        print("%d words with %s (%s) in %s" % (len(r["words"]), r["engine"], r["language"], a.out))
    elif a.cmd == "build":
        data = json.load(open(a.words))
        words = data["words"] if isinstance(data, dict) else data
        words = [{"w": w["w"], "start": w["start"], "end": w["end"], **({"speaker": w["speaker"]} if w.get("speaker") else {})} for w in words]
        if a.script:
            words = apply_script(words, open(a.script).read())
        caps = build(words, a.style)
        json.dump(caps, open(a.out, "w"), indent=1)
        if a.srt:
            open(a.srt, "w").write(srt(caps))
        if a.jsx:
            open(a.jsx, "w").write(jsx(caps))
        bad = check(caps, a.style)
        print("%d captions in %s%s" % (len(caps), a.out, "" if not bad else "; %d to look at:" % len(bad)))
        for b in bad:
            print("  " + b)
    else:
        bad = check(json.load(open(a.caps)), a.style)
        for b in bad:
            print("FAIL", b)
        print("PASS" if not bad else "%d problem(s)" % len(bad))
        sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
