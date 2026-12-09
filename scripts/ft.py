#!/usr/bin/env python3
"""format-teardown CLI. Run through scripts/ft.sh (it owns the venv).

  new      <slug> [--title T] [--lens core,animated] [--target rick-clips-sat] [--note "brief"]
  rank     <slug> <channel/playlist URL> [--top 8] [--scan 60] [--min-views N]
  add      <slug> <url|file>... [--group theirs|ours]
  fetch    <slug> [--direct]
  measure  <slug> [--asr auto|whisper|captions|none] [--model small.en] [--force]
  sheets   <slug>
  ai       <slug> [--vision] [--audio] [--model M] [--max-usd 0.50] [--only id,id]
  report   <slug> [--target NAME]
  run      <slug>                      fetch + measure + sheets + report (no paid calls)
  status   <slug>
  library                              every teardown with its headline numbers
  lenses                               list lens files
"""
import argparse
import datetime
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ftlib import ai, fetch, measure, paths, report  # noqa: E402


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def cmd_new(a):
    d = paths.teardown_dir(a.slug)
    if os.path.exists(os.path.join(d, "teardown.json")):
        sys.exit("teardown %s already exists (%s)" % (a.slug, d))
    os.makedirs(os.path.join(d, "videos"), exist_ok=True)
    lenses = [x for x in (a.lens or "core").split(",") if x]
    if "core" not in lenses:
        lenses.insert(0, "core")
    for n in lenses:
        if not os.path.exists(os.path.join(paths.LENSES, n + ".md")):
            sys.exit("no lens %r (have: %s)" % (n, ", ".join(sorted(f[:-3] for f in os.listdir(paths.LENSES) if f.endswith(".md") and not f.startswith("_")))))
    m = {"slug": a.slug, "title": a.title or a.slug, "created": now(), "note": a.note or "", "lenses": lenses,
         "target": a.target, "options": {"whip_delta": 0.12, "pause_min": 0.3}, "sources": []}
    paths.save_manifest(a.slug, m)
    print("created %s\n  lenses: %s\n  next: ft.sh rank %s <channel url>   or   ft.sh add %s <url>..." % (d, ", ".join(lenses), a.slug, a.slug))


def _add(m, url, group, extra=None):
    sid = fetch.source_id(url)
    if any(s["id"] == sid for s in m["sources"]):
        return False
    s = {"id": sid, "url": os.path.abspath(url) if os.path.exists(url) else url, "group": group, "added": now()}
    s.update(extra or {})
    m["sources"].append(s)
    return True


def cmd_rank(a):
    m = paths.load_manifest(a.slug)
    chan, items = fetch.list_channel(a.url, scan=a.scan, direct=a.direct)
    items = [i for i in items if i.get("views")]
    if a.min_views:
        items = [i for i in items if i["views"] >= a.min_views]
    items.sort(key=lambda i: -i["views"])
    print("%s: %d listed with views (scanned the latest %d)" % (chan, len(items), a.scan))
    for i in items[: max(a.top * 2, 15)]:
        print("  %10s  %-12s %s" % ("{:,}".format(i["views"]), i["id"], (i.get("title") or "")[:70]))
    added = 0
    for i in items[: a.top]:
        url = i["url"] if (i.get("url") or "").startswith("http") else "https://www.youtube.com/shorts/%s" % i["id"]
        added += _add(m, url, "theirs", {"title": i.get("title"), "views_at_rank": i["views"], "from": a.url})
    m.setdefault("ranked_from", []).append({"url": a.url, "channel": chan, "at": now(), "scan": a.scan, "top": a.top})
    paths.save_manifest(a.slug, m)
    print("added %d (top %d by views). Flat listings carry no upload date: check the era by eye, or use --scan to "
          "limit to the latest uploads." % (added, a.top))


def cmd_add(a):
    m = paths.load_manifest(a.slug)
    n = sum(_add(m, u, a.group) for u in a.urls)
    paths.save_manifest(a.slug, m)
    print("added %d source(s) as %s" % (n, a.group))


def cmd_fetch(a):
    m = paths.load_manifest(a.slug)
    bad = 0
    for s in m["sources"]:
        try:
            p = fetch.fetch_one(a.slug, s, direct=a.direct)
            print("  ok   %s  %s" % (s["id"], os.path.getsize(p) // 1024), "KB")
        except Exception as e:
            bad += 1
            print("  FAIL %s  %s" % (s["id"], str(e).strip().splitlines()[-1][:200]))
    if bad:
        print("%d failed. YouTube bot-walls the box IP: check X_SCRAPING_PROXY, or download elsewhere and `add` the file." % bad)


def cmd_measure(a):
    m = paths.load_manifest(a.slug)
    opts = dict(m.get("options") or {})
    opts.update({"asr": a.asr, "model": a.model})
    if a.language:
        opts["language"] = a.language
    for s in m["sources"]:
        vd = paths.video_dir(a.slug, s["id"])
        if a.force:
            for f in ("words.json", "cuts.json", "measures.json"):
                if os.path.exists(os.path.join(vd, f)):
                    os.remove(os.path.join(vd, f))
        r = measure.measure_video(a.slug, s, opts)
        if r is None:
            print("  skip %s (not fetched)" % s["id"])
            continue
        sp, ed = r["speech"], r.get("editing", {})
        print("  %-12s %5.1fs  %4s words  %4s w/s  %3s shots  ASL %4s  [%s]" % (
            s["id"], r["duration"], sp.get("words"), sp.get("wps", "-"), ed.get("shots"), ed.get("asl"), r["transcript_source"]))


def cmd_sheets(a):
    m = paths.load_manifest(a.slug)
    for s in m["sources"]:
        r = measure.sheets_video(a.slug, s)
        print("  %s %s" % (s["id"], "ok" if r else "skip (measure first)"))


def cmd_ai(a):
    m = paths.load_manifest(a.slug)
    kinds = [k for k, on in (("vision", a.vision), ("audio", a.audio)) if on] or ["vision"]
    only = set(a.only.split(",")) if a.only else None
    usd = ai.run(a.slug, m, kinds, a.model, a.max_usd, only)
    print("spent $%.4f this run, $%.4f total on this teardown" % (usd, ai.spent(a.slug)))


def cmd_report(a):
    draft = report.build(a.slug, a.target)
    final = os.path.join(paths.teardown_dir(a.slug), "report.md")
    dst = os.path.join(paths.teardown_dir(a.slug), "report.draft.md")
    os.replace(draft, dst)
    if not os.path.exists(final):
        shutil.copyfile(dst, final)
        print("wrote %s (fill sections 3-5 in place)" % final)
    else:
        print("wrote %s (report.md already exists and was left alone: merge the new numbers by hand)" % dst)


def cmd_run(a):
    cmd_fetch(argparse.Namespace(slug=a.slug, direct=False))
    cmd_measure(argparse.Namespace(slug=a.slug, asr="auto", model="small.en", force=False, language=None))
    cmd_sheets(a)
    cmd_report(argparse.Namespace(slug=a.slug, target=None))


def cmd_status(a):
    m = paths.load_manifest(a.slug)
    print("%s  (%s)  lenses=%s target=%s" % (m["title"], paths.teardown_dir(a.slug), ",".join(m["lenses"]), m.get("target")))
    for s in m["sources"]:
        vd = paths.video_dir(a.slug, s["id"])
        have = [f for f in ("video.mp4", "words.json", "measures.json", "sheet_shots.jpg", "ai_vision.md", "ai_audio.md")
                if os.path.exists(os.path.join(vd, f))]
        print("  %-6s %-14s %s" % (s.get("group"), s["id"], " ".join(have)))
    print("spend: $%.4f" % ai.spent(a.slug))


def cmd_library(a):
    root = os.path.join(paths.home(), "teardowns")
    if not os.path.isdir(root):
        print("no teardowns yet")
        return
    for slug in sorted(os.listdir(root)):
        sp = os.path.join(root, slug, "summary.json")
        m = json.load(open(os.path.join(root, slug, "teardown.json")))
        line = "%-24s %-40s %2d videos" % (slug, m["title"][:40], len(m["sources"]))
        if os.path.exists(sp):
            t = json.load(open(sp))["theirs"]
            g = lambda k: (t.get(k) or {}).get("median")
            line += "  w/s %s  ASL %s  len %s" % (g("speech.wps"), g("editing.asl"), g("duration"))
        print(line)


def cmd_lenses(a):
    for f in sorted(os.listdir(paths.LENSES)):
        if f.endswith(".md"):
            head = open(os.path.join(paths.LENSES, f), encoding="utf-8").read().split("\n")
            desc = next((l.split(":", 1)[1].strip() for l in head[:6] if l.startswith("description:")), "")
            print("  %-22s %s" % (f[:-3], desc))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("new"); s.add_argument("slug"); s.add_argument("--title"); s.add_argument("--lens")
    s.add_argument("--target"); s.add_argument("--note"); s.set_defaults(f=cmd_new)
    s = sub.add_parser("rank"); s.add_argument("slug"); s.add_argument("url"); s.add_argument("--top", type=int, default=8)
    s.add_argument("--scan", type=int, default=60); s.add_argument("--min-views", type=int, default=0)
    s.add_argument("--direct", action="store_true"); s.set_defaults(f=cmd_rank)
    s = sub.add_parser("add"); s.add_argument("slug"); s.add_argument("urls", nargs="+")
    s.add_argument("--group", choices=["theirs", "ours"], default="theirs"); s.set_defaults(f=cmd_add)
    s = sub.add_parser("fetch"); s.add_argument("slug"); s.add_argument("--direct", action="store_true"); s.set_defaults(f=cmd_fetch)
    s = sub.add_parser("measure"); s.add_argument("slug"); s.add_argument("--asr", default="auto",
                                                                          choices=["auto", "whisper", "captions", "none"])
    s.add_argument("--model", default="small.en"); s.add_argument("--language"); s.add_argument("--force", action="store_true")
    s.set_defaults(f=cmd_measure)
    s = sub.add_parser("sheets"); s.add_argument("slug"); s.set_defaults(f=cmd_sheets)
    s = sub.add_parser("ai"); s.add_argument("slug"); s.add_argument("--vision", action="store_true")
    s.add_argument("--audio", action="store_true"); s.add_argument("--model", default=ai.DEFAULT_MODEL)
    s.add_argument("--max-usd", type=float, default=0.50); s.add_argument("--only"); s.set_defaults(f=cmd_ai)
    s = sub.add_parser("report"); s.add_argument("slug"); s.add_argument("--target"); s.set_defaults(f=cmd_report)
    s = sub.add_parser("run"); s.add_argument("slug"); s.set_defaults(f=cmd_run)
    s = sub.add_parser("status"); s.add_argument("slug"); s.set_defaults(f=cmd_status)
    s = sub.add_parser("library"); s.set_defaults(f=cmd_library)
    s = sub.add_parser("lenses"); s.set_defaults(f=cmd_lenses)
    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
