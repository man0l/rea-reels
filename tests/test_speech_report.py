import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

from ftlib import paths, report, speech  # noqa: E402


def words(text, start=0.0, step=0.3, gap_after=None):
    gap_after = gap_after or {}
    out, t = [], start
    for i, w in enumerate(text.split()):
        out.append({"w": w, "t": round(t, 3), "e": round(t + 0.25, 3)})
        t += step + gap_after.get(i, 0.0)
    return out


class SpeechStats(unittest.TestCase):
    def test_sentences_pauses_markers(self):
        ws = words("He sawed gaps into a railroad. You see, two companies were racing. Nobody laughed?",
                   gap_after={5: 0.5})
        s = speech.stats(ws, duration=5.0, markers=["you see", "nobody"])
        self.assertEqual(s["words"], 14)
        self.assertEqual(s["sentences"], 3)
        self.assertEqual(s["hook_words"], 6)
        self.assertEqual(s["questions"], 1)
        self.assertFalse(s["hook_is_question"])
        self.assertEqual(s["pauses"], 1)
        self.assertAlmostEqual(s["markers"]["you see"]["t"], ws[6]["t"])
        self.assertEqual(s["person"]["third"], 1)

    def test_no_punctuation(self):
        s = speech.stats(words("he put a bronze ball in a dragon's mouth"), duration=3.0)
        self.assertIsNone(s["sentences"])
        self.assertEqual(s["hook_words"], 9)

    def test_empty(self):
        self.assertFalse(speech.stats([], 10.0)["has_voice"])


class Report(unittest.TestCase):
    def test_build_with_target(self):
        with tempfile.TemporaryDirectory() as h:
            os.environ["FT_HOME"] = h
            slug = "t"
            os.makedirs(paths.teardown_dir(slug))
            m = {"slug": slug, "title": "T", "lenses": ["core"], "target": "rick-clips-sat", "options": {},
                 "sources": [{"id": "a", "group": "theirs"}, {"id": "b", "group": "theirs"}, {"id": "c", "group": "ours"}]}
            paths.save_manifest(slug, m)
            for vid, wps, asl in (("a", 3.6, 2.4), ("b", 3.4, 2.2), ("c", 2.8, 1.2)):
                os.makedirs(paths.video_dir(slug, vid))
                json.dump({"id": vid, "group": "ours" if vid == "c" else "theirs", "duration": 40.0,
                           "speech": {"wps": wps, "markers": {}}, "editing": {"asl": asl}},
                          open(os.path.join(paths.video_dir(slug, vid), "measures.json"), "w"))
            out = open(report.build(slug), encoding="utf-8").read()
            self.assertIn("| w/s | 3.50 [3.40–3.60] | 2.80 | 3.50 | ✗ |", out)
            self.assertIn("### Hook (0–3 s)", out)


if __name__ == "__main__":
    unittest.main()
