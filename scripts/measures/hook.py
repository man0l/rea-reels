"""The first 3 seconds: how much happens before a scroller decides."""
NAME = "hook"


def run(ctx):
    cuts, words = ctx["cuts"], ctx["words"]
    first_word = words[0]["t"] if words else None
    return {
        "cuts_in_first_3s": sum(1 for c in cuts if c < 3.0),
        "words_in_first_3s": sum(1 for w in words if w["t"] < 3.0),
        "first_word_at": first_word,
        "silent_open": first_word is None or first_word > 0.6,
    }
