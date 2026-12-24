# SPDX-License-Identifier: AGPL-3.0-only
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'BOGOM-ADAPT'), str(root / 'BOGOM-CORE/v2')]
import bogom_platform as target
import adapt_inventory


class TestProcess(unittest.TestCase):
    def test_width(self):
        for name, bits, expected in [('AMD64',64,'x86_64'), ('i686',32,'x86'),
                                     ('aarch64',64,'arm64'), ('armv7l',32,'armv7'),
                                     ('armv6l',32,'armv6'), ('s390x',64,'s390x'),
                                     ('riscv64',64,'riscv64'), ('ppc64',64,'ppc64le')]:
            self.assertEqual(target.machine(name,bits,'little'),expected)
        self.assertEqual(target.machine('ppc64',64,'big'),'ppc64')

    def test_process_cache(self):
        with patch.object(target.platform,'machine',return_value='arm64'):
            first=target.profile()
        with patch.object(target.platform,'machine',return_value='x86_64'):
            second=target.profile()
        self.assertNotEqual(first['cache_key'],second['cache_key'])

    def test_budget(self):
        with patch.object(target.platform,'system',return_value='Linux'), \
             patch.object(target,'limit',return_value=96*1024**2):
            info=adapt_inventory.snapshot()
            self.assertTrue(info['process']['compact'])
            self.assertFalse(info['capabilities_granted'])
            self.assertEqual(info['process']['memory_limit'],96*1024**2)
