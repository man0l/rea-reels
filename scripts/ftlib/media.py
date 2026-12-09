"""ffmpeg helpers: probe, cut detection, frame grabs, audio extract, loudness."""
import os
import re
import subprocess

from . import paths


def _ff(args, timeout=600):
    return subprocess.run([paths.ffmpeg(), "-hide_banner", "-nostdin"] + args, capture_output=True, text=True,
                          timeout=timeout)


def probe(path):
    """Duration, size and fps from ffmpeg's stderr (imageio-ffmpeg ships no ffprobe)."""
    err = _ff(["-i", path]).stderr
    out = {"duration": None, "width": None, "height": None, "fps": None, "has_audio": " Audio:" in err}
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    if m:
        out["duration"] = round(int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)), 3)
    m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", err)
    if m:
        out["width"], out["height"] = int(m.group(1)), int(m.group(2))
    m = re.search(r"([\d.]+) fps", err)
    if m:
        out["fps"] = float(m.group(1))
    return out


def shot_changes(path, whip_delta=0.12, fps=30, min_shot=0.25):
    """New camera setups: hard cuts AND fast transitions (whip pans, smash zooms, short dissolves).

    ffmpeg's scene score misses most of Rick's Clips' changes: they are 0.2-0.8 s whips, not one-frame cuts. So:
    decode a 36x64 thumbnail stream, mark frames whose change is well above the video's own median, group them
    into bursts, and keep a burst when the frame before it and the frame after it differ (a new setup):
      cut  = burst of 1-2 frames with a spike;  whip = 3-24 frames, endpoints differ > whip_delta;
      move = longer burst whose endpoints differ a lot (a long camera move into a new framing).
    Tuned on Rick's Clips (25/25/28 vs 27/27/28 counted by vidIQ's watcher) and our R1 render (27 vs 23 true;
    in-shot camera moves read as whips). Treat counts as +-15 %. Returns [(t, kind)]."""
    import numpy as np
    w, h = 36, 64
    r = subprocess.run([paths.ffmpeg(), "-v", "error", "-nostdin", "-i", path, "-an", "-vf",
                        "fps=%d,scale=%d:%d,format=rgb24" % (fps, w, h), "-f", "rawvideo", "-"], capture_output=True,
                       timeout=900)
    a = np.frombuffer(r.stdout, np.uint8)
    a = a[: len(a) // (w * h * 3) * (w * h * 3)].reshape(-1, h, w, 3).astype(np.float32) / 255.0
    if len(a) < 3:
        return []
    d = np.abs(np.diff(a, axis=0)).mean(axis=(1, 2, 3))  # d[i]: change from frame i to i+1
    hot = d > max(0.02, 3 * float(np.median(d)))
    out, i = [], 0
    while i < len(d):
        if not hot[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(d) and (hot[j + 1] or (j + 2 < len(d) and hot[j + 2])):  # bridge 1-frame dips
            j += 1
        n = j - i + 1
        delta = float(np.abs(a[min(len(a) - 1, j + 2)] - a[max(0, i - 1)]).mean())
        kind = "cut" if n <= 2 else ("whip" if n <= 24 else "move")
        keep = (kind == "cut" and d[i:j + 1].max() > 0.05) or (kind == "whip" and delta > whip_delta) or (
            kind == "move" and delta > 0.25)
        t = round((i + j + 2) / 2.0 / fps, 3)
        if keep and t >= min_shot and (not out or t - out[-1][0] >= min_shot):
            out.append((t, kind))
        i = j + 1
    return out


def frame(path, t, out, width=360):
    _ff(["-ss", "%.3f" % max(0.0, t), "-i", path, "-frames:v", "1", "-vf", "scale=%d:-2" % width, "-q:v", "4", "-y", out])
    return out if os.path.exists(out) else None


def frames_fps(path, fps, out_dir, width=240, start=0.0, dur=None):
    """Grab frames at a fixed rate into out_dir/%05d.jpg; returns [(t, file)]."""
    os.makedirs(out_dir, exist_ok=True)
    for f in os.listdir(out_dir):
        os.remove(os.path.join(out_dir, f))
    args = ["-ss", "%.3f" % start, "-i", path]
    if dur:
        args += ["-t", "%.3f" % dur]
    _ff(args + ["-vf", "fps=%s,scale=%d:-2" % (fps, width), "-q:v", "5", os.path.join(out_dir, "%05d.jpg")])
    files = sorted(os.listdir(out_dir))
    return [(start + (i + 0.5) / float(fps), os.path.join(out_dir, f)) for i, f in enumerate(files)]


def wav16k(path, out):
    if not os.path.exists(out):
        _ff(["-i", path, "-vn", "-ac", "1", "-ar", "16000", "-y", out])
    return out if os.path.exists(out) else None


def loudness(path):
    """Integrated loudness (LUFS) and loudness range of the whole mix."""
    err = _ff(["-i", path, "-vn", "-af", "ebur128", "-f", "null", "-"]).stderr
    tail = err[err.rfind("Summary:"):] if "Summary:" in err else err
    i = re.search(r"I:\s+(-?[\d.]+) LUFS", tail)
    lra = re.search(r"LRA:\s+([\d.]+) LU", tail)
    return {"lufs": float(i.group(1)) if i else None, "lra": float(lra.group(1)) if lra else None}
