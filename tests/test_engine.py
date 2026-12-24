import base64
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from engine import voice
from engine.animation import walk
from engine.camera import Shot, metrics
from engine.characters import pose
from engine.characters.presets import dew, pip, ren
from engine.checks import _contacts
from engine.core import Mesh, V
from engine.lettering import burmese_font, lettering, shape
from engine.scene import Scene


class TestLettering(unittest.TestCase):
    def test_latin(self):
        m = Mesh()
        width, height = lettering(m, "AthanLab", V(1, 2, 3), 0.5)
        v, i = m.pack()
        self.assertAlmostEqual(np.ptp(v[:, 0]), width, places=2)
        self.assertAlmostEqual(np.ptp(v[:, 1]), height, places=2)
        np.testing.assert_allclose((v[:, :3].max(0) + v[:, :3].min(0)) / 2, [1, 2, 3], atol=0.01)
        self.assertEqual(i.max(), len(v) - 1)
        self.assertLessEqual(lettering(Mesh(), "AthanLab", V(0, 0, 0), 5, fit=2)[0], 2.0001)

    def test_typing_grows_and_ends_complete(self):
        counts = []
        for show in (0, 0.5, 1):
            m = Mesh()
            lettering(m, "Hello", V(0, 0, 0), 1, show=show)
            counts.append(m.count)
        self.assertEqual(counts[0], 0)
        self.assertTrue(0 < counts[1] < counts[2] == 4 * len(shape("Hello")[0]))

    def test_missing_letter_is_an_error(self):
        with self.assertRaises(ValueError):
            shape("\u4f60")

    @unittest.skipUnless(burmese_font(), "no Burmese font on this computer")
    def test_burmese_is_shaped(self):
        # The vowel sign E is stored after its consonant and drawn before it, inside one syllable.
        rows, width, _ = shape("\u1000\u1031")
        self.assertEqual(rows[:, 3].max(), 0)
        self.assertGreater(width, shape("\u1000")[1] * 1.3)
        # A stacked consonant goes under the first one: taller, hardly wider.
        single, stacked = shape("\u1000"), shape("\u1000\u1039\u1000")
        self.assertGreater(stacked[2], single[2] * 1.4)
        self.assertLess(stacked[1], single[1] * 1.2)
        # Latin and Burmese together
        self.assertGreater(shape("AthanLab \u1014\u1032\u1037")[1], shape("AthanLab")[1])


class TestEngine(unittest.TestCase):
    def test_alignment(self):
        alignment = dict(
            characters=list("Hi!  A"),
            character_start_times_seconds=[0, 0.1, 0.2, 0.3, 0.4, 0.5],
            character_end_times_seconds=[0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
        )
        with TemporaryDirectory() as tmp, patch.object(voice, "_api") as api:
            path = Path(tmp)
            api.return_value = {"audio_base64": base64.b64encode(b"sample"), "alignment": alignment}
            voice.synthesize(path, "Hi!  A", "demo", "model", 1.0)
            self.assertEqual(api.call_args.args[0], "text-to-speech/demo/with-timestamps")
            self.assertEqual(
                json.loads((path / "words.json").read_text()),
                [dict(w="Hi!", s=0, e=0.3), dict(w="A", s=0.5, e=0.6)],
            )
            api.return_value = {"words": [dict(text="Hi", type="word", start=0, end=0.2)]}
            voice.transcribe(path, path / "voice.mp3", "Hi!")
            self.assertEqual(json.loads((path / "words.json").read_text())[0]["w"], "Hi!")
            self.assertEqual((path / "voice.mp3").read_bytes(), b"sample")
            alignment["characters"].pop()
            with self.assertRaises(ValueError):
                voice._words(alignment)

    def test_overlapping_words(self):
        with self.assertRaises(ValueError):
            voice._validate([dict(w="One", s=0, e=0.5), dict(w="two", s=0.4, e=0.9)])

    def test_plant_and_slip(self):
        shot = Shot("follow", 0, [(0, (0, 1.5, 6), (0, 1.5, 0), 55), (1, (1, 1.5, 6), (1, 1.5, 0), 55)])

        def drift(animate):
            scene = Scene(1, [shot], lambda m: None, animate)
            rows = _contacts(scene, shot, scene.frames())
            self.assertTrue(any(row["held"] for row in rows))
            return max(max(r["toe_px"], r["heel_px"]) for r in rows)

        for hero in (dew, pip, ren):
            for run in (True, False):
                self.assertLess(drift(lambda m, t: walk(m, t, hero, V(0, 0, 0), 1.4, running=run)), 2)
        self.assertGreater(drift(lambda m, t: pose(m, t, dew, V(t, 0, 0))), 2)

    def test_cut_and_static_camera(self):
        keys = [(0, (1, 2, 6), (0, 1, 0), 55), (2, (1, 2, 6), (0, 1, 0), 55)]
        scene = Scene(2, [Shot("one", 0, keys), Shot("two", 1, keys)], lambda m: None, lambda m, t: None)
        self.assertEqual(scene.frames("two"), range(30, 60))
        self.assertAlmostEqual(metrics(scene.shot(30), np.arange(30, 60) / 30)["isolated_jerk_pct"], 0)
