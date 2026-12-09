# rea-reels: reverse engineer anything reels

Reverse engineer reel formats. This repo holds the `format-teardown` skill.

A Paperclip agent skill that tears down a short-form video format from its best videos and reports, with measured
numbers and contact-sheet evidence, what our version is missing. See [SKILL.md](SKILL.md) for the workflow.

```
scripts/ft.sh          venv bootstrap + CLI entry (yt-dlp, imageio-ffmpeg, faster-whisper, pillow)
scripts/ft.py          CLI: new, rank, add, fetch, measure, sheets, ai, report, run, status, library, lenses
scripts/ftlib/         fetch (yt-dlp + proxy), media (ffmpeg), speech (Whisper + stats), sheets, measure, report, ai
scripts/measures/      measure plugins, auto-discovered: editing, hook, packaging, mix  <- add yours here
lenses/                report rubrics per format family: core, animated, live-action, screen, ai-generated  <- and here
targets/               our formats' design numbers for the gap table: rick-clips-sat  <- and here
tests/                 python3 -m unittest discover tests
```

Quick start:

```bash
scripts/ft.sh new demo --lens core,animated --target rick-clips-sat
scripts/ft.sh rank demo https://www.youtube.com/@RicksClips3000/shorts --top 6
scripts/ft.sh add demo ~/our_latest.mp4 --group ours
scripts/ft.sh run demo        # free: fetch + measure + sheets + report.draft.md / report.md
```
