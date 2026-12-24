# SPDX-License-Identifier: AGPL-3.0-only
from pathlib import Path
import subprocess
import sys
import unittest


class Text3DGuide(unittest.TestCase):
    def test_published_counts(self):
        script = Path(__file__).resolve().parents[1] / 'tools/text3d_examples.py'
        result = subprocess.check_output([sys.executable, '-I', '-B', script], text=True)
        guide = (script.parents[1] / 'BOGOM-INTELLIGENCE/TEXT3D.md').read_text()
        rows = [line.split('|') for line in guide.splitlines() if line.startswith('| `')]
        self.assertEqual(len(rows), 5)
        self.assertEqual([f'{int(r[3]):2}  {r[1].strip().strip(chr(96))}' for r in rows],
                         result.splitlines())
