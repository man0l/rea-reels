"""Word-timed transcript (local faster-whisper, or YouTube json3 auto captions) and the speech numbers built on it."""
import json
import os
import re

SENT_END = re.compile(r"[.!?]+[\"')\]]*$")


def whisper_words(wav, model="small.en", language=None):
    """[{w, t, e}] from faster-whisper on CPU. small.en takes ~1x real time on the agent box; base.en ~3x faster."""
    import wave

    import numpy as np
    from faster_whisper import WhisperModel
    m = WhisperModel(model, device="cpu", compute_type="int8",
                     download_root=os.path.join(os.environ.get("FT_HOME", "/tmp"), "models"))
    lang = language or ("en" if model.endswith(".en") else None)
    # Hand Whisper the samples: its own file decoder breaks on newer PyAV releases.
    with wave.open(wav, "rb") as f:
        audio = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32768.0
    segs, _ = m.transcribe(audio, language=lang, word_timestamps=True, beam_size=5, vad_filter=False)
    return [{"w": w.word.strip(), "t": round(float(w.start), 3), "e": round(float(w.end), 3)}
            for s in segs for w in (s.words or []) if w.word.strip()]


def json3_words(path):
    """[{w, t, e}] from YouTube json3 auto captions. No punctuation and no word ends (e = next start, capped)."""
    d = json.load(open(path, encoding="utf-8"))
    ws = []
    for ev in d.get("events", []):
        base = ev.get("tStartMs", 0)
        for s in ev.get("segs") or []:
            txt = (s.get("utf8") or "").strip()
            if txt and txt != "\n":
                ws.append({"w": txt, "t": round((base + s.get("tOffsetMs", 0)) / 1000.0, 3)})
    for i, w in enumerate(ws):
        nxt = ws[i + 1]["t"] if i + 1 < len(ws) else w["t"] + 0.4
        w["e"] = round(min(nxt, w["t"] + 0.6), 3)
    return ws


def sentences(words):
    """Split on sentence punctuation. Without punctuation (json3) this returns one sentence: stats say so."""
    out, cur = [], []
    for w in words:
        cur.append(w)
        if SENT_END.search(w["w"]):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def _norm(s):
    return re.sub(r"[^a-z0-9' ]+", "", s.lower())


def find_phrases(words, phrases):
    """First time each phrase is spoken: {phrase: t or None}."""
    toks = [_norm(w["w"]) for w in words]
    out = {}
    for ph in phrases:
        p = _norm(ph).split()
        out[ph] = None
        for i in range(len(toks) - len(p) + 1):
            if toks[i:i + len(p)] == p:
                out[ph] = words[i]["t"]
                break
    return out


PERSON = {
    "first": {"i", "i'm", "i've", "i'd", "me", "my", "mine", "we", "our", "us"},
    "second": {"you", "you're", "your", "yours", "you've", "you'll", "yourself"},
    "third": {"he", "she", "they", "his", "her", "their", "him", "them", "he's", "she's", "they're"},
}


def stats(words, duration, pause_min=0.3, markers=()):
    """The speech numbers every teardown reports. All times in seconds, positions as % of the runtime."""
    if not words:
        return {"words": 0, "has_voice": False}
    n = len(words)
    span = max(0.01, words[-1]["e"] - words[0]["t"])
    sents = sentences(words)
    punct = len(sents) > 1
    lens = [len(s) for s in sents]
    gaps = [(words[i]["e"], words[i + 1]["t"] - words[i]["e"]) for i in range(n - 1)]
    pauses = [(round(t, 2), round(g, 2)) for t, g in gaps if g >= pause_min]
    toks = [_norm(w["w"]) for w in words]
    person = {k: sum(1 for t in toks if t in v) for k, v in PERSON.items()}
    hook = sents[0] if punct else words[:12]
    pace10 = []
    t = 0.0
    while t < duration:
        c = sum(1 for w in words if t <= w["t"] < t + 10)
        pace10.append(round(c / min(10.0, duration - t), 2))
        t += 10
    mk = find_phrases(words, markers)
    return {
        "has_voice": True,
        "words": n,
        "wps": round(n / duration, 2),
        "wps_speaking": round(n / span, 2),
        "first_word_at": words[0]["t"],
        "last_word_at": words[-1]["e"],
        "sentences": len(sents) if punct else None,
        "words_per_sentence": round(n / len(sents), 1) if punct else None,
        "longest_sentence": max(lens) if punct else None,
        "pauses": len(pauses),
        "pause_total": round(sum(g for _, g in pauses), 2),
        "pause_list": pauses,
        "hook_text": " ".join(w["w"] for w in hook),
        "hook_words": len(hook),
        "hook_ends_at": hook[-1]["e"],
        "questions": sum(1 for s in sents if s[-1]["w"].rstrip("\"')").endswith("?")) if punct else None,
        "hook_is_question": bool(punct and hook[-1]["w"].rstrip("\"')").endswith("?")),
        "person": person,
        "wps_per_10s": pace10,
        "markers": {k: (None if v is None else {"t": v, "pct": round(100 * v / duration, 1)}) for k, v in mk.items()},
        "last_line": " ".join(w["w"] for w in sents[-1]) if punct else " ".join(w["w"] for w in words[-12:]),
    }
