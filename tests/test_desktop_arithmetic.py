# SPDX-License-Identifier: AGPL-3.0-only
from pathlib import Path
import sys
import unittest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / name) for name in (
    'BOGOM-CORE/v2', 'BOGOM-INTELLIGENCE/gpu/text3d', 'BOGOM-MOTION')]
from desktop_dialogue import calculate


class ArithmeticTests(unittest.TestCase):
    def test_expression(self):
        self.assertEqual(calculate('Посчитай (2 + 3) × 1,5'), '(2 + 3) * 1,5 = 7,5')
        self.assertEqual(calculate('Чему равно 2+3*4?'), '2+3*4 = 14')
        self.assertEqual(calculate('12/(3-3)'), 'На ноль делить нельзя.')
        self.assertEqual(calculate('два плюс три'), '2 + 3 = 5.')

    def test_reject(self):
        for text in ('покажи птицу', '2**8', '3//2', 'abs(-4)', '1+' * 80 + '1',
                     '999999999*999999999+1', '3+()'):
            with self.subTest(text=text):
                self.assertIsNone(calculate(text))
