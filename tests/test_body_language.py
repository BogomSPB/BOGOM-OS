# SPDX-License-Identifier: AGPL-3.0-only
from pathlib import Path
import sqlite3
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "BOGOM-INTELLIGENCE"))
from body_language import Patterns


class TestPatterns(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE body_language_v1(body TEXT PRIMARY KEY,payload TEXT)")
        self.p = Patterns(self.db, "bird")

    def test_composition_restart_and_counterexamples(self):
        for i in range(120):
            self.p.observe(i, i, [10, 11, 12, 11][i % 4], 1)
            if i < 20:
                self.assertFalse(self.p.summary()["concepts"])
        concepts = self.p.summary()["concepts"]
        self.assertTrue(any(c["pattern"] == "+0/+0" and c["follows"] == "-0" for c in concepts))
        self.p.save(self.db)
        restored = Patterns(self.db, "bird")
        self.assertEqual(restored.summary()["concepts"], concepts)
        self.assertFalse(restored.pending)
        self.assertFalse(Patterns(self.db, "wolf").rules)
        for i in range(64):
            restored.observe(i, i, i, 1)
        self.assertNotIn("+0/+0", [c["pattern"] for c in restored.summary()["concepts"]])

    def test_no_constant_or_gap_evidence(self):
        for i in range(100):
            self.p.observe(i, i, 1, 1)
        self.assertFalse(self.p.summary()["concepts"])
        for args in [(101,101,2,2),(102,110,2,2),(103,111,1,None),(104,112,3,3)]:
            self.p.observe(*args)
        self.assertEqual(self.p.summary()["events"], 99)

    def test_invalid_sample_breaks_prediction_chain(self):
        for field in range(4):
            for bad in (None, float("nan"), float("inf"), -float("inf"), True, "1"):
                with self.subTest(field=field, bad=bad):
                    model = Patterns(self.db, "bird")
                    for i in range(5):
                        model.observe(i, i, i, 1)
                    self.assertTrue(model.pending)
                    sample = [5, 5, 5, 1]
                    sample[field] = bad
                    model.observe(*sample)
                    self.assertFalse(model.pending)
                    model.observe(6, 6, 6, 1)
                    self.assertEqual(model.summary()["events"], 4)
                    model.observe(7, 7, 7, 1)
                    self.assertEqual(model.summary()["events"], 5)

    def test_damage(self):
        self.p.save(self.db)
        self.db.execute("UPDATE body_language_v1 SET payload=replace(payload,'bird','wolf')")
        with self.assertRaises(ValueError):
            Patterns(self.db, "bird")
