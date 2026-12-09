"""Aggregate measures.json files into report.md: per-video table, group summaries, gaps vs ours/target, lens sections."""
import datetime
import json
import os
import re
import statistics

from . import paths

# (dotted key, column label, format). Add rows here when you add a measure plugin you want in the table.
METRICS = [
    ("packaging.views", "Views", "n"),
    ("duration", "Length s", ".1f"),
    ("speech.words", "Words", "d"),
    ("speech.wps", "w/s", ".2f"),
    ("speech.words_per_sentence", "Words/sentence", ".1f"),
    ("speech.longest_sentence", "Longest", "d"),
    ("speech.pauses", "Pauses", "d"),
    ("speech.pause_total", "Pause s", ".1f"),
    ("speech.hook_ends_at", "Hook ends s", ".1f"),
    ("editing.shots", "Shots", "d"),
    ("editing.asl", "ASL s", ".2f"),
    ("editing.whips", "Whips", "d"),
    ("editing.first_cut_at", "1st cut s", ".1f"),
    ("editing.cuts_mid_sentence_pct", "Cuts mid-sentence %", "d"),
    ("hook.cuts_in_first_3s", "Cuts 0-3 s", "d"),
    ("packaging.like_rate_pct", "Like %", ".2f"),
    ("packaging.comment_rate_pct", "Comment %", ".3f"),
    ("mix.lufs", "LUFS", ".1f"),
]


def get(d, key):
    for k in key.split("."):
        if not isinstance(d, dict) or k not in d:
            return None
        d = d[k]
    return d


def fmt(v, f):
    if v is None:
        return "–"
    if f == "n":
        return "%.1fM" % (v / 1e6) if v >= 1e6 else ("%.0fK" % (v / 1e3) if v >= 1e3 else str(v))
    if f == "d":
        return "%d" % round(v)
    return format(v, f)


def load_all(slug, m):
    out = []
    for s in m["sources"]:
        p = os.path.join(paths.video_dir(slug, s["id"]), "measures.json")
        if os.path.exists(p):
            out.append((s, json.load(open(p, encoding="utf-8"))))
    return out


def summary(rows, key):
    vals = [get(r, key) for r in rows]
    vals = [v for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if not vals:
        return None
    return {"median": statistics.median(vals), "min": min(vals), "max": max(vals), "n": len(vals)}


def load_target(name):
    if not name:
        return None
    p = name if os.path.exists(name) else os.path.join(paths.TARGETS, name if name.endswith(".json") else name + ".json")
    return json.load(open(p, encoding="utf-8"))


def lens_sections(names):
    out = []
    for n in names:
        p = os.path.join(paths.LENSES, n + ".md")
        if not os.path.exists(p):
            out.append("> lens `%s` not found in lenses/\n" % n)
            continue
        txt = open(p, encoding="utf-8").read()
        txt = re.sub(r"^---.*?---\s*", "", txt, flags=re.S)
        out.append(txt.strip() + "\n")
    return out


def build(slug, target=None):
    m = paths.load_manifest(slug)
    data = load_all(slug, m)
    theirs = [d for s, d in data if s.get("group", "theirs") == "theirs"]
    ours = [d for s, d in data if s.get("group") == "ours"]
    tgt = load_target(target or m.get("target"))
    L = []
    L.append("# Format teardown: %s\n" % m.get("title", slug))
    L.append("_Generated %s by format-teardown. Numbers are measured; sections marked **Read:** are filled by the "
             "agent from the contact sheets (and the optional `ai` pass)._\n" % datetime.date.today().isoformat())
    if m.get("note"):
        L.append("**Brief:** %s\n" % m["note"])
    src_line = ", ".join(sorted({(d.get("packaging") or {}).get("channel") or "?" for d in theirs})) or "–"
    L.append("**Sample:** %d of theirs (%s), %d of ours. Transcripts: %s. Shot changes: hard cuts + whips "
             "(whip_delta %s; in-shot camera moves can read as whips, treat shot counts as ±15 %%).\n" % (
                 len(theirs), src_line, len(ours),
                 ", ".join(sorted({d.get("transcript_source", "?") for _, d in data})) or "–",
                 m.get("options", {}).get("whip_delta", 0.12)))

    def table(rows, title):
        if not rows:
            return
        L.append("\n### %s\n" % title)
        L.append("| Video | " + " | ".join(c for _, c, _ in METRICS) + " |")
        L.append("|---|" + "---|" * len(METRICS))
        for r in rows:
            name = (get(r, "packaging.title") or r["id"])[:48]
            L.append("| %s | " % name + " | ".join(fmt(get(r, k), f) for k, _, f in METRICS) + " |")
        L.append("| **median** | " + " | ".join(fmt((summary(rows, k) or {}).get("median"), f) for k, _, f in METRICS) + " |")

    L.append("\n## 1. Measured\n")
    table(theirs, "Theirs")
    table(ours, "Ours")

    # Marker positions (the "You see" style pivots), as % of runtime.
    mk_rows = []
    for r in theirs + ours:
        mk = get(r, "speech.markers") or {}
        hits = ["%s %s%%" % (k, v["pct"]) for k, v in mk.items() if v]
        mk_rows.append("- **%s** (%s): %s" % ((get(r, "packaging.title") or r["id"])[:48], r["group"], ", ".join(hits) or "none"))
    if mk_rows:
        L.append("\n### Spoken pivots (first time each marker phrase is said, % of runtime)\n")
        L += mk_rows
    L.append("\n### Hooks and last lines\n")
    for r in theirs + ours:
        L.append("- **%s** (%s): hook \"%s\" (%s words, ends %.1f s) · last line \"%s\"" % (
            (get(r, "packaging.title") or r["id"])[:48], r["group"], get(r, "speech.hook_text") or "–",
            get(r, "speech.hook_words") or 0, get(r, "speech.hook_ends_at") or 0, get(r, "speech.last_line") or "–"))

    # Gaps: theirs range vs ours median, and vs the target spec if given.
    if ours or tgt:
        L.append("\n## 2. Gaps (measured)\n")
        L.append("Flag `✗` = ours (or our spec) sits outside their min–max range.\n")
        L.append("| Metric | Theirs median [min–max] | Ours median | Our spec | Flag |")
        L.append("|---|---|---|---|---|")
        tm = (tgt or {}).get("metrics", {})
        for k, label, f in METRICS:
            s = summary(theirs, k)
            o = summary(ours, k)
            t = tm.get(k)
            tv = t.get("value") if isinstance(t, dict) else t
            if not s or (o is None and tv is None):
                continue
            check = [v for v in [(o or {}).get("median"), tv] if isinstance(v, (int, float))]
            flag = "✗" if any(v < s["min"] or v > s["max"] for v in check) else "✓"
            L.append("| %s | %s [%s–%s] | %s | %s | %s |" % (label, fmt(s["median"], f), fmt(s["min"], f), fmt(s["max"], f),
                                                         fmt((o or {}).get("median"), f), fmt(tv, f), flag))
        if tgt:
            L.append("\nSpec: `%s` (%s)\n" % (tgt.get("name"), tgt.get("source", "")))

    L.append("\n## 3. Read from the sheets\n")
    L.append("Fill every question with evidence (video, timestamp, sheet). Delete questions that do not apply to this "
             "format; add new ones under the lens they belong to.\n")
    L += lens_sections(m.get("lenses") or ["core"])

    L.append("\n## 4. What we're missing, ranked by likely impact\n\n1. _gap → what they do (evidence) → what we do → "
             "proposed change → how to test it_\n")
    L.append("\n## 5. Proposed next steps and cost\n\n_Cheapest test first. No rendering, voicing or posting without "
             "the board's OK._\n")

    L.append("\n## Appendix: files per video\n")
    for s, d in data:
        vd = os.path.relpath(paths.video_dir(slug, s["id"]), paths.teardown_dir(slug))
        L.append("- `%s` (%s): %s/sheet_shots.jpg · sheet_hook.jpg · sheet_1fps.jpg · transcript.txt · measures.json" % (
            s["id"], s.get("group", "theirs"), vd))
    out = os.path.join(paths.teardown_dir(slug), "report.md")
    open(out, "w", encoding="utf-8").write("\n".join(L) + "\n")
    summ = {"theirs": {k: summary(theirs, k) for k, _, _ in METRICS}, "ours": {k: summary(ours, k) for k, _, _ in METRICS}}
    json.dump(summ, open(os.path.join(paths.teardown_dir(slug), "summary.json"), "w"), indent=1)
    return out
