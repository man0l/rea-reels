"""Contact sheets the agent reads (Read tool on the PNG) to do the qualitative lenses: camera, acting, text, world."""
import os
import textwrap

from PIL import Image, ImageDraw, ImageFont

from . import media


def _font(size):
    for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"]:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def grid(tiles, out, cols=6, title=None, caption_lines=1, width=None):
    """tiles: [(image_path, label)]. Labels sit under each frame; caption_lines rows of text are reserved."""
    tiles = [(p, l) for p, l in tiles if p and os.path.exists(p)]
    if not tiles:
        return None
    ims = [Image.open(p).convert("RGB") for p, _ in tiles]
    w = width or ims[0].width
    ims = [im.resize((w, int(im.height * w / im.width))) for im in ims]
    h = max(im.height for im in ims)
    fs = max(11, w // 18)
    font = _font(fs)
    lab_h = (fs + 3) * caption_lines + 6
    top = fs * 2 + 10 if title else 0
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * w, top + rows * (h + lab_h)), (16, 16, 16))
    d = ImageDraw.Draw(sheet)
    if title:
        d.text((8, 6), title, fill=(255, 255, 255), font=_font(fs + 4))
    chars = max(8, int(w / (fs * 0.6)))
    for i, (im, (_, label)) in enumerate(zip(ims, tiles)):
        x, y = (i % cols) * w, top + (i // cols) * (h + lab_h)
        sheet.paste(im, (x, y))
        lines = textwrap.wrap(label, chars)[:caption_lines]
        for j, ln in enumerate(lines):
            d.text((x + 4, y + h + 3 + j * (fs + 3)), ln, fill=(255, 230, 80) if j == 0 else (230, 230, 230), font=font)
    sheet.save(out, quality=82, optimize=True)
    return out


def contact(video, vd, duration, fps=1.0, cols=8):
    fr = media.frames_fps(video, fps, os.path.join(vd, "frames_1fps"), width=200)
    return grid([(p, "%.1fs" % t) for t, p in fr], os.path.join(vd, "sheet_1fps.jpg"), cols=cols,
                title="%s fps contact sheet, %.1f s" % (fps, duration))


def hook(video, vd, seconds=5.0, fps=4, cols=10):
    fr = media.frames_fps(video, fps, os.path.join(vd, "frames_hook"), width=200, dur=seconds)
    return grid([(p, "%.2fs" % t) for t, p in fr], os.path.join(vd, "sheet_hook.jpg"), cols=cols,
                title="hook: first %.0f s at %d fps" % (seconds, fps))


def shots(video, vd, cut_times, duration, words, cols=6):
    """One frame per shot (its middle) with the shot number, length and the words spoken over it."""
    bounds = [0.0] + list(cut_times) + [duration]
    d = os.path.join(vd, "frames_shots")
    os.makedirs(d, exist_ok=True)
    tiles = []
    for i in range(len(bounds) - 1):
        a, b = bounds[i], bounds[i + 1]
        p = media.frame(video, (a + b) / 2, os.path.join(d, "%03d.jpg" % (i + 1)), width=270)
        said = " ".join(w["w"] for w in words if a <= w["t"] < b)
        tiles.append((p, "#%d %.1fs (%.1f s)  %s" % (i + 1, a, b - a, said)))
    return grid(tiles, os.path.join(vd, "sheet_shots.jpg"), cols=cols, caption_lines=4,
                title="one frame per shot: #, start, length, words spoken over it")
