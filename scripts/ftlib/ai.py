"""Optional paid pass over OpenRouter (Gemini by default), with a hard dollar cap.

- vision: the shot sheet + hook sheet + timed transcript -> a beat-by-beat breakdown answering the chosen lenses.
- audio:  the soundtrack -> narrator voice, delivery, music bed, SFX density, mix. (The agent cannot listen; this can.)

Cost comes from OpenRouter's own usage accounting (usage.cost) and is logged to spend.jsonl in the teardown.
"""
import base64
import json
import os
import re
import subprocess
import time
import urllib.request

from . import paths

URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "google/gemini-3.5-flash"


def key():
    k = os.environ.get("OPEN_ROUTER_API_KEY") or os.environ.get("OPENROUTER_API_KEY")
    if not k:
        raise SystemExit("no OpenRouter key (OPEN_ROUTER_API_KEY / OPENROUTER_API_KEY)")
    return k


def call(model, content, max_tokens=4000):
    body = {"model": model, "messages": [{"role": "user", "content": content}], "max_tokens": max_tokens,
            "temperature": 0.2, "usage": {"include": True}}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={
        "Authorization": "Bearer " + key(), "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        d = json.load(r)
    if "error" in d:
        raise RuntimeError(d["error"])
    txt = d["choices"][0]["message"]["content"]
    return txt, float((d.get("usage") or {}).get("cost") or 0.0)


def _img(p):
    return {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(open(p, "rb").read()).decode()}}


def lens_questions(names):
    out = []
    for n in names:
        p = os.path.join(paths.LENSES, n + ".md")
        if os.path.exists(p):
            out.append(re.sub(r"^---.*?---\s*", "", open(p, encoding="utf-8").read(), flags=re.S))
    return "\n\n".join(out)


def vision_prompt(lenses, transcript, measures):
    return ("You are breaking down a short-form video format so another team can reproduce what makes it work.\n"
            "You get: a sheet with one frame per detected shot (number, start time, length, words spoken over it), a "
            "4 fps sheet of the first seconds, the timed transcript and the measured numbers.\n"
            "1. Write a beat-by-beat breakdown: for each beat give the time range, what is said, what we see (shot "
            "type, camera move, who acts and how, on-screen text and where), and the beat's job (hook, setup, "
            "escalation, false confirmation, reveal, payoff, CTA, loop...).\n"
            "2. Then answer every question below that applies, citing shot numbers and times. Say 'can't tell from "
            "stills' instead of guessing about motion or sound.\n"
            "3. End with the 5 most reusable rules of this format, as imperative one-liners.\n\n"
            "QUESTIONS (lenses):\n%s\n\nMEASURED:\n%s\n\nTRANSCRIPT:\n%s" % (
                lenses, json.dumps(measures, ensure_ascii=False)[:6000], transcript[:12000]))


AUDIO_PROMPT = (
    "Describe this short-form video's soundtrack for a team that wants to reproduce it. Cover: 1) narrator: "
    "apparent age, accent, pitch, energy, how fast the mood swings, whether they voice other characters; 2) delivery: "
    "pace, where they pause, emphasis tricks; 3) music: genre, tempo, where it changes or drops out, loop points; "
    "4) SFX: rough count per 10 s and which actions get one; 5) mix: voice vs music balance, loudness, any "
    "ducking. Give timestamps. Then 3 casting notes for a TTS voice that would match.")


def log_spend(slug, rec):
    with open(os.path.join(paths.teardown_dir(slug), "spend.jsonl"), "a") as f:
        f.write(json.dumps(rec) + "\n")


def spent(slug):
    p = os.path.join(paths.teardown_dir(slug), "spend.jsonl")
    if not os.path.exists(p):
        return 0.0
    return sum(json.loads(l).get("usd", 0.0) for l in open(p) if l.strip())


def run(slug, m, kinds, model, max_usd, only=None):
    total = 0.0
    for s in m["sources"]:
        if only and s["id"] not in only:
            continue
        vd = paths.video_dir(slug, s["id"])
        mp = os.path.join(vd, "measures.json")
        if not os.path.exists(mp):
            continue
        for kind in kinds:
            out = os.path.join(vd, "ai_%s.md" % kind)
            if os.path.exists(out):
                continue
            if total >= max_usd:
                print("  stop: hit the $%.2f cap" % max_usd)
                return total
            if kind == "vision":
                sh = [os.path.join(vd, f) for f in ("sheet_shots.jpg", "sheet_hook.jpg") if os.path.exists(os.path.join(vd, f))]
                if not sh:
                    print("  %s: no sheets yet (run sheets first)" % s["id"])
                    continue
                tr = open(os.path.join(vd, "transcript.txt"), encoding="utf-8").read() if os.path.exists(os.path.join(vd, "transcript.txt")) else ""
                meas = json.load(open(mp, encoding="utf-8"))
                content = [{"type": "text", "text": vision_prompt(lens_questions(m.get("lenses") or ["core"]), tr, meas)}] + [_img(p) for p in sh]
            else:
                mp3 = os.path.join(vd, "audio.mp3")
                if not os.path.exists(mp3):
                    subprocess.run([paths.ffmpeg(), "-v", "error", "-i", os.path.join(vd, "video.mp4"), "-vn", "-ac", "1",
                                    "-b:a", "64k", "-y", mp3], check=True)
                content = [{"type": "text", "text": AUDIO_PROMPT},
                           {"type": "input_audio", "input_audio": {"data": base64.b64encode(open(mp3, "rb").read()).decode(), "format": "mp3"}}]
            t0 = time.time()
            try:
                txt, usd = call(model, content)
            except Exception as e:
                print("  %s %s failed: %s" % (s["id"], kind, e))
                continue
            total += usd
            open(out, "w", encoding="utf-8").write("<!-- %s, %s, $%.4f -->\n%s\n" % (model, kind, usd, txt))
            log_spend(slug, {"id": s["id"], "kind": kind, "model": model, "usd": usd, "secs": round(time.time() - t0, 1)})
            print("  %s %s: $%.4f -> %s" % (s["id"], kind, usd, os.path.relpath(out, paths.teardown_dir(slug))))
    return total
