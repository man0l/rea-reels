"""Editing rhythm: shot count, average shot length, cut density over time, and how often cuts land on a spoken word."""
NAME = "editing"


def run(ctx):
    cuts, dur, words = ctx["cuts"], ctx["duration"], ctx["words"]
    shots = len(cuts) + 1
    bounds = [0.0] + cuts + [dur]
    lens = sorted(b - a for a, b in zip(bounds, bounds[1:]))
    # Mid-sentence cuts: the picture changes while a sentence is still being spoken (Rick's Clips cuts on the
    # noun being said) instead of waiting for the sentence to end. Needs punctuation (Whisper, not json3).
    from ftlib import speech
    sents = speech.sentences(words) if words else []
    spans = [(s[0]["t"] + 0.1, s[-1]["e"] - 0.1) for s in sents] if len(sents) > 1 else []
    mid = sum(1 for c in cuts if any(a < c < b for a, b in spans)) if spans else None
    per10 = []
    t = 0.0
    while t < dur:
        per10.append(sum(1 for c in cuts if t <= c < t + 10))
        t += 10
    return {
        "shots": shots,
        "asl": round(dur / shots, 2),
        "median_shot": round(lens[len(lens) // 2], 2),
        "shortest_shot": round(lens[0], 2),
        "longest_shot": round(lens[-1], 2),
        "first_cut_at": cuts[0] if cuts else None,
        "cuts_per_10s": per10,
        "hard_cuts": ctx.get("cut_kinds", []).count("cut"),
        "whips": ctx.get("cut_kinds", []).count("whip") + ctx.get("cut_kinds", []).count("move"),
        "cuts_mid_sentence_pct": round(100.0 * mid / len(cuts), 0) if cuts and mid is not None else None,
    }
