"""Where things live: the data home (teardowns, venv), the repo (lenses, targets, templates), ffmpeg."""
import json
import os
import re
import shutil
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LENSES = os.path.join(REPO, "lenses")
TARGETS = os.path.join(REPO, "targets")
TEMPLATES = os.path.join(REPO, "templates")
MEASURES = os.path.join(REPO, "scripts", "measures")


def home():
    return os.environ.get("FT_HOME") or "/paperclip/instances/default/data/format-teardown/%s" % os.environ.get(
        "PAPERCLIP_COMPANY_ID", "default")


def teardown_dir(slug):
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", slug):
        sys.exit("slug must be lowercase letters, digits, '.', '_' or '-': %r" % slug)
    return os.path.join(home(), "teardowns", slug)


def load_manifest(slug):
    p = os.path.join(teardown_dir(slug), "teardown.json")
    if not os.path.exists(p):
        sys.exit("no teardown %r (create it with: ft.sh new %s)" % (slug, slug))
    return json.load(open(p, encoding="utf-8"))


def save_manifest(slug, m):
    p = os.path.join(teardown_dir(slug), "teardown.json")
    tmp = p + ".tmp"
    json.dump(m, open(tmp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    os.replace(tmp, p)


def video_dir(slug, vid):
    return os.path.join(teardown_dir(slug), "videos", vid)


def ffmpeg():
    """$FFMPEG, then PATH, then the static build from imageio-ffmpeg (the agent box has no system ffmpeg)."""
    for c in [os.environ.get("FFMPEG"), shutil.which("ffmpeg")]:
        if c and os.path.exists(c):
            return c
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        sys.exit("no ffmpeg: set $FFMPEG or run through scripts/ft.sh (it installs imageio-ffmpeg)")


def proxy():
    """X_SCRAPING_PROXY as a URL yt-dlp accepts (scheme optional in the env var)."""
    p = os.environ.get("FT_PROXY") or os.environ.get("X_SCRAPING_PROXY") or ""
    if p and "://" not in p:
        p = "http://" + p
    return p
