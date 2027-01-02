# SPDX-License-Identifier: AGPL-3.0-only
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "BOGOM-INTELLIGENCE/gpu/text3d"))
import solids
import text3d


class TestText3DMesh(unittest.TestCase):
    def test_rocket_with_four_fins_mesh_validity(self):
        parts = text3d.assemble("ракету с четырьмя стабилизаторами")
        self.assertTrue(parts)
        pts, faces = solids.mesh(parts)
        self.assertTrue(pts)
        self.assertTrue(faces)

        for vertex in pts:
            self.assertEqual(len(vertex), 3)
            for coord in vertex:
                self.assertTrue(math.isfinite(coord))

        vertex_count = len(pts)
        for face in faces:
            self.assertEqual(len(face), 3)
            for idx in face:
                self.assertIsInstance(idx, int)
                self.assertFalse(isinstance(idx, bool))
                self.assertGreaterEqual(idx, 0)
                self.assertLess(idx, vertex_count)
