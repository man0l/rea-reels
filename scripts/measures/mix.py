"""Overall loudness of the mix (a quiet master is a common gap against outliers)."""
from ftlib import media

NAME = "mix"


def run(ctx):
    if not ctx["probe"].get("has_audio"):
        return {"has_audio": False}
    return dict(media.loudness(ctx["video"]), has_audio=True)
