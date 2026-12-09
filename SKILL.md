---
name: format-teardown
description: Tear down any short-form video format (YouTube Shorts, TikTok, Reels; animated, stickman, blocky, live-action, screen, AI-generated) from a channel, playlist, links or local files. Downloads the top videos with yt-dlp through the residential proxy, measures pace, sentences, pauses, cuts, shot lengths, hook and pivots with ffmpeg and local Whisper, builds contact sheets the agent reads for camera, acting, text and story, optionally runs a capped Gemini vision/audio pass, and writes a report with a measured gap table against our own videos or a format spec. A base to extend with lenses (rubrics), measure plugins and targets. Use when the board says "tear down", "break down", "what are we missing vs", or shares a channel to learn a format from.
---

# format-teardown

A repeatable way to learn a short-form format from its best videos and say, with numbers and evidence, what our
version is missing. It is format-agnostic on purpose: the numbers (pace, cuts, pauses, hook, pivots, engagement)
work for any video, and the format-specific judgement lives in **lenses** you pick per teardown and can add to.

It came out of the Rick's Clips teardown (SLA-1862, Dec 2026), which was done by hand. This skill is that method
as tooling, so the next teardown starts from a measured table instead of a blank page.

## What it costs
- **Free by default:** yt-dlp, ffmpeg (bundled), local Whisper on CPU, contact sheets, the report. No Modal, no
  rendering, no posting.
- **Paid, opt-in only:** `ft.sh ai` (OpenRouter, Gemini by default). Hard cap per run with `--max-usd`
  (default $0.50); every call's real cost is logged to `spend.jsonl`. A 60 s video is roughly $0.01–0.03 per pass.
  Say the expected spend in the issue before running it.

## Where things live
- Code, lenses, targets: this repo.
- Data: `$FT_HOME` (default `/paperclip/instances/default/data/format-teardown/<companyId>`), with the venv and
  `teardowns/<slug>/`:
  - `teardown.json` (manifest: sources, groups, lenses, target, options), `report.draft.md` (regenerated),
    `report.md` (yours to fill; never overwritten), `summary.json`, `spend.jsonl`;
  - `videos/<id>/`: `video.mp4`, `info.json`, `captions.json3`, `words.json`, `transcript.txt`, `cuts.json`,
    `measures.json`, `sheet_shots.jpg`, `sheet_hook.jpg`, `sheet_1fps.jpg`, `ai_vision.md`, `ai_audio.md`.
- Downloaded videos are reference material only: never re-upload them, and never post them anywhere.

## Requirements
- `X_SCRAPING_PROXY` (residential proxy; `FT_PROXY` overrides; `--direct` skips it). YouTube bot-walls the agent
  box's IP, so without the proxy YouTube downloads fail.
- `node` on PATH (yt-dlp uses it for YouTube's JS challenge).
- `OPEN_ROUTER_API_KEY` only for `ft.sh ai`.
- `scripts/ft.sh` creates the venv on first use (yt-dlp, imageio-ffmpeg, faster-whisper, pillow; ~1 min).

## Workflow

```bash
S=<this skill dir>/scripts/ft.sh
$S lenses                                   # pick lenses: core is always on
$S new <slug> --title "..." --lens core,animated --target rick-clips-sat --note "what the board asked"
$S rank <slug> https://www.youtube.com/@Channel/shorts --top 8 --scan 60   # top N by views
$S add  <slug> <url|file> ...               # or hand-picked links / local files (TikTok, IG, X work if public)
$S add  <slug> /path/to/our_render.mp4 --group ours                       # our version, for the gap table
$S run  <slug>                              # fetch + measure + sheets + report, all free
$S ai   <slug> --vision --audio --max-usd 0.30                             # optional, paid, capped
$S report <slug>                            # refresh report.draft.md after more videos or the ai pass
$S status <slug>   ;   $S library           # progress / every teardown so far
```

### T1. Scope it with the board's words
Write the brief into `--note`. Decide the sample: top 6–8 by views from the **current era** of the channel (styles
change; `rank` prints the top 15 so you can check titles and drop old-style ones by editing `teardown.json`), plus 1
weak recent video for contrast. Add our closest current video(s) as `--group ours`.

### T2. Fetch, measure, sheets (`run`)
- Whisper `small.en` on CPU by default (~1× real time). For non-English videos pass `measure --model small --language xx`.
  If Whisper fails, YouTube's `captions.json3` is used (word times but no punctuation, so sentence stats are blank).
- Shot changes = hard cuts + fast transitions (whip pans, smash zooms, short dissolves), from a thumbnail-difference
  detector (`ftlib/media.py: shot_changes`). ffmpeg's scene score alone found 2 shots in a 26-shot Rick's Clips video.
  Check `sheet_shots.jpg`: too many shots means in-shot camera moves read as whips (raise `options.whip_delta` in
  `teardown.json`, default 0.12), too few means slow transitions were missed (lower it). Then `measure --force`.

### T3. Read the sheets (the agent's job, free)
Open `sheet_hook.jpg`, `sheet_shots.jpg` and `sheet_1fps.jpg` with the Read tool for every video, alongside
`transcript.txt`. Answer every lens question in `report.md` §3 with evidence (video, timestamp or shot number).
You can't hear the audio: either run `ai --audio` or write "not checked".

### T4. Optional AI pass (paid)
`ai --vision` sends the shot and hook sheets + transcript + numbers and asks for a beat-by-beat breakdown answering
the lenses. `ai --audio` describes narrator, delivery, music, SFX and mix. Treat the output as a second opinion:
verify claims against the sheets before they go into the report.

### T5. Gaps and proposals
§2 of the report is the measured gap table (their min–max vs our median and our target spec, `✗` = outside their
range). §4: rank what we're missing by likely impact, each with evidence → what we do now → proposed change → how to
test it. §5: the cheapest test first, with cost. Keep content facts out of a format teardown unless asked.

### T6. Deliver
- Upload `report.md` as an issue document (key `teardown` or `report`) and attach 2–4 of the most telling sheets
  (paperclip skill: `paperclip-upload-artifact.sh`). Local paths alone are not a deliverable.
- In the comment: the sample, the 3–5 biggest gaps, the proposed next step and its cost, and what was not checked.
- No rendering, voicing, scheduling or posting off the back of a teardown without the board's explicit OK.

## Extending it (this is meant to be built on)
- **New lens** (format-specific questions): copy `lenses/_template.md` to `lenses/<name>.md`, then
  `new <slug> --lens core,<name>`. Each `###` becomes a report section; each bullet is a question.
- **New number**: drop `scripts/measures/<name>.py` with `NAME = "<name>"` and `run(ctx) -> dict`. `ctx` has
  `video, vd, duration, probe, info, words, cuts, speech, opts`. It runs automatically on `measure`. To show it in
  the tables, add a row to `METRICS` in `scripts/ftlib/report.py` (`"<name>.<key>"`).
- **New target spec** (our format's numbers): copy `targets/_template.json`; keys are METRICS rows.
- **New spoken pivots** to track: set `options.markers` in `teardown.json` (default list in `ftlib/measure.py`).
- Run `python3 -m unittest discover tests` after changing the speech or report code.

## Known limits
- `rank` uses the channel listing: views are rounded and there are no upload dates. Check the era by eye.
- Instagram and TikTok often need login cookies for yt-dlp; if a fetch fails, get the file another way and `add` it.
- The vidIQ MCP (`watch_shortform_content`, transcripts) is a useful cross-check when yt-dlp is walled entirely.
- Shot counts are ±15 %. Pace numbers are from Whisper word timings (good to ~0.1 s).
