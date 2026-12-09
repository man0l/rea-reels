"""Per-video measurement: probe, transcript, cuts, speech stats, then every plugin in scripts/measures/."""
import importlib.util
import json
import os
import sys
import traceback

from . import media, paths, sheets, speech

DEFAULT_MARKERS = ["you see", "imagine", "but", "so", "turns out", "the reason", "that's why", "here's", "because",
                   "until", "then", "follow", "send this", "comment", "link in bio", "subscribe"]


def plugins():
    """Every scripts/measures/*.py with NAME and run(ctx) -> dict. Drop a file in to add a measure."""
    if paths.MEASURES not in sys.path:
        sys.path.insert(0, os.path.dirname(paths.MEASURES))
    out = []
    for f in sorted(os.listdir(paths.MEASURES)):
        if not f.endswith(".py") or f.startswith("_"):
            continue
        spec = importlib.util.spec_from_file_location("ft_measure_" + f[:-3], os.path.join(paths.MEASURES, f))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        if hasattr(mod, "run"):
            out.append((getattr(mod, "NAME", f[:-3]), mod))
    return out


def transcript(vd, video, asr="auto", model="small.en", language=None):
    """Cached words.json. asr: auto (Whisper, else captions), whisper, captions, none."""
    p = os.path.join(vd, "words.json")
    if os.path.exists(p):
        return json.load(open(p, encoding="utf-8"))
    words, src = [], "none"
    cap = os.path.join(vd, "captions.json3")
    if asr in ("auto", "whisper"):
        try:
            wav = media.wav16k(video, os.path.join(vd, "audio16k.wav"))
            words, src = speech.whisper_words(wav, model=model, language=language), "whisper:" + model
        except Exception as e:  # no model download, OOM, ...: fall back to captions
            if asr == "whisper":
                raise
            print("  whisper failed (%s), trying captions" % e)
    if not words and asr in ("auto", "captions") and os.path.exists(cap):
        words, src = speech.json3_words(cap), "youtube-json3"
    d = {"source": src, "words": words}
    json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    return d


def measure_video(slug, src, opts):
    vd = paths.video_dir(slug, src["id"])
    video = os.path.join(vd, "video.mp4")
    if not os.path.exists(video):
        return None
    pr = media.probe(video)
    dur = pr["duration"] or 0.0
    info_p = os.path.join(vd, "info.json")
    info = json.load(open(info_p, encoding="utf-8")) if os.path.exists(info_p) else {}
    tr = transcript(vd, video, asr=opts.get("asr", "auto"), model=opts.get("model", "small.en"),
                    language=opts.get("language"))
    words = tr["words"]
    cp = os.path.join(vd, "cuts.json")
    wd = float(opts.get("whip_delta", 0.12))
    cached = json.load(open(cp)) if os.path.exists(cp) else None
    if cached and cached.get("whip_delta") == wd:
        cuts, kinds = cached["cuts"], cached["kinds"]
    else:
        ch = media.shot_changes(video, whip_delta=wd)
        cuts, kinds = [t for t, _ in ch], [k for _, k in ch]
        json.dump({"whip_delta": wd, "cuts": cuts, "kinds": kinds}, open(cp, "w"))
    markers = opts.get("markers") or DEFAULT_MARKERS
    out = {"id": src["id"], "group": src.get("group", "theirs"), "url": src.get("url"),
           "duration": dur, "size": [pr["width"], pr["height"]], "fps": pr["fps"],
           "transcript_source": tr["source"],
           "speech": speech.stats(words, dur, pause_min=float(opts.get("pause_min", 0.3)), markers=markers)}
    ctx = {"slug": slug, "src": src, "vd": vd, "video": video, "duration": dur, "probe": pr, "info": info,
           "words": words, "cuts": cuts, "cut_kinds": kinds, "opts": opts, "speech": out["speech"]}
    for name, mod in plugins():
        try:
            out[name] = mod.run(ctx)
        except Exception:
            out[name] = {"error": traceback.format_exc(limit=2)}
    json.dump(out, open(os.path.join(vd, "measures.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    # Readable transcript with timings, for the agent and the report appendix.
    with open(os.path.join(vd, "transcript.txt"), "w", encoding="utf-8") as f:
        for s in speech.sentences(words):
            f.write("[%6.2f-%6.2f] %s\n" % (s[0]["t"], s[-1]["e"], " ".join(w["w"] for w in s)))
    return out


def sheets_video(slug, src, hook_seconds=5.0):
    vd = paths.video_dir(slug, src["id"])
    video = os.path.join(vd, "video.mp4")
    mp = os.path.join(vd, "measures.json")
    if not (os.path.exists(video) and os.path.exists(mp)):
        return None
    m = json.load(open(mp, encoding="utf-8"))
    words = json.load(open(os.path.join(vd, "words.json"), encoding="utf-8"))["words"]
    cuts = json.load(open(os.path.join(vd, "cuts.json")))["cuts"]
    return {"contact": sheets.contact(video, vd, m["duration"]),
            "hook": sheets.hook(video, vd, seconds=hook_seconds),
            "shots": sheets.shots(video, vd, cuts, m["duration"], words)}
