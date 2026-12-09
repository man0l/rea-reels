"""Pick and download the videos to tear down: any yt-dlp URL (YouTube, TikTok, Instagram, X, ...) or a local file.

YouTube bot-walls the agent box's IP, so every yt-dlp call goes through X_SCRAPING_PROXY when it is set
(FT_PROXY overrides it; --direct skips it).
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

from . import paths

INFO_KEYS = ["id", "title", "description", "uploader", "channel", "channel_url", "channel_follower_count",
             "view_count", "like_count", "comment_count", "duration", "upload_date", "timestamp", "webpage_url",
             "extractor", "tags", "width", "height", "fps", "language"]


def ytdlp_base(direct=False):
    cmd = [sys.executable, "-m", "yt_dlp", "--no-warnings", "--js-runtimes", "node", "--ffmpeg-location", paths.ffmpeg()]
    px = "" if direct else paths.proxy()
    if px:
        cmd += ["--proxy", px]
    return cmd


def _run(cmd, timeout):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def list_channel(url, scan=60, direct=False):
    """Flat-list up to `scan` entries of a channel / playlist / tab. Views come from the listing (no per-video calls)."""
    r = _run(ytdlp_base(direct) + ["--flat-playlist", "--playlist-end", str(scan), "-J", url], timeout=300)
    if r.returncode != 0:
        sys.exit("yt-dlp could not list %s:\n%s" % (url, r.stderr[-1500:]))
    d = json.loads(r.stdout)
    out = []
    for e in d.get("entries") or []:
        if e.get("_type") == "playlist":  # a channel root lists its tabs; recurse into none, ask for /shorts or /videos
            continue
        out.append({"id": e.get("id"), "url": e.get("url") or e.get("webpage_url"), "title": e.get("title"),
                    "views": e.get("view_count"), "duration": e.get("duration")})
    return d.get("channel") or d.get("uploader") or d.get("title"), out


def source_id(s):
    if os.path.exists(s):
        base = os.path.splitext(os.path.basename(s))[0]
        return re.sub(r"[^A-Za-z0-9_-]+", "-", base)[:60] or "local"
    m = re.search(r"(?:shorts/|v=|youtu\.be/|/video/|/reel/|/p/|/status/)([A-Za-z0-9_-]{5,})", s)
    return m.group(1) if m else re.sub(r"[^A-Za-z0-9_-]+", "-", s)[-40:]


def fetch_one(slug, src, direct=False, captions=True):
    """Download one source into videos/<id>/video.mp4 (+ info.json, captions.json3). Idempotent."""
    vd = paths.video_dir(slug, src["id"])
    os.makedirs(vd, exist_ok=True)
    mp4 = os.path.join(vd, "video.mp4")
    if os.path.exists(mp4) and os.path.getsize(mp4) > 0:
        return mp4
    if os.path.exists(src["url"]):
        shutil.copyfile(src["url"], mp4)
        json.dump({"id": src["id"], "title": src.get("title") or os.path.basename(src["url"])},
                  open(os.path.join(vd, "info.json"), "w"), indent=1)
        return mp4
    tmpl = os.path.join(vd, "dl.%(ext)s")
    # Word-timed auto captions ride along in the same call: a free fallback when local Whisper is unavailable.
    # --ignore-errors keeps a caption 429 (common) from aborting the video download.
    subs = ["--ignore-errors", "--write-auto-subs", "--sub-langs", "en-orig", "--sub-format", "json3"] if (
        captions and "youtu" in src["url"]) else []
    last = ""
    for attempt in range(3):
        r = _run(ytdlp_base(direct) + ["-f", "bv*[height<=1080]+ba/b[height<=1080]/b", "--merge-output-format", "mp4",
                                       "--write-info-json", "--no-playlist", "-o", tmpl] + subs + [src["url"]], timeout=600)
        got = [p for p in glob.glob(os.path.join(vd, "dl.mp4"))]
        if got:
            os.replace(got[0], mp4)
            break
        last = r.stderr[-1200:]
        time.sleep(5 * (attempt + 1))
    else:
        raise RuntimeError("download failed for %s:\n%s" % (src["url"], last))
    raw = os.path.join(vd, "dl.info.json")
    if os.path.exists(raw):
        info = json.load(open(raw, encoding="utf-8"))
        json.dump({k: info.get(k) for k in INFO_KEYS}, open(os.path.join(vd, "info.json"), "w", encoding="utf-8"),
                  indent=1, ensure_ascii=False)
        os.remove(raw)
    caps = sorted(glob.glob(os.path.join(vd, "dl.*.json3")))
    if caps:
        os.replace(caps[0], os.path.join(vd, "captions.json3"))
    for p in glob.glob(os.path.join(vd, "dl.*")):  # leftover partial streams
        os.remove(p)
    return mp4
