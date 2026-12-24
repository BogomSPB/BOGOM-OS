# SPDX-License-Identifier: AGPL-3.0-only
"""Reproduce the geometry counts in the bilingual Text3D guide."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'BOGOM-INTELLIGENCE/gpu/text3d'))
from text3d import assemble

EXAMPLES = (
    ('робот', 13),
    ('робот с крыльями', 23),
    ('замок', 12),
    ('замок с тремя башнями', 7),
    ('ракету с четырьмя стабилизаторами', 12),
)

if __name__ == '__main__':
    for prompt, expected in EXAMPLES:
        actual = len(assemble(prompt))
        if actual != expected:
            raise SystemExit(f'{prompt}: expected {expected}, got {actual}')
        print(f'{actual:2}  {prompt}')
