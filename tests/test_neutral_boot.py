# SPDX-License-Identifier: AGPL-3.0-only
"""Exercise the actual neutral archive without any installed Python packages."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
CORE = Path("BOGOM-CORE/v2")


class NeutralBootTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name).resolve()
        cls.code = cls.root / "CORE без профиля"
        bundle = cls.root / "bundle"
        subprocess.run([sys.executable, "-E", "-s", "-S", "-B", ROOT / CORE / "build_neutral.py", bundle],
                       check=True, capture_output=True, timeout=30)
        with zipfile.ZipFile(bundle / "source.zip") as archive:
            archive.extractall(cls.code)
        if (cls.code / "BOGOM-SOUL").exists() or (cls.code / CORE / "soul_runtime.py").exists():
            raise AssertionError("Unexpected personal runtime")

    def launch(self, *args, data=b"", expected=0):
        proc = subprocess.run([sys.executable, "-E", "-s", "-S", "-B", *args],
                              cwd=self.code, input=data, capture_output=True, timeout=30,
                              env={"HOME": str(self.root), "TMPDIR": str(self.root), "LANG": "C.UTF-8"})
        self.assertEqual(proc.returncode, expected, proc.stderr)
        return json.loads(proc.stdout)

    def test_status_and_missing_capability(self):
        for extra, code, mode in [((), 0, "ready"), (("--require", "vision.observe"), 2, "safe_mode")]:
            report = self.launch(CORE / "corectl.py", "status", *extra, expected=code)
            self.assertEqual(report["identity"], "neutral")
            self.assertEqual(report["mode"], mode)

    def test_receipt_survives_restart_without_a_profile(self):
        report = self.launch(CORE / "local_core.py")
        self.assertEqual(report["after_tick"], "ready")
        self.assertTrue(report["new_boot"])
        self.assertTrue(report["durable_receipt"]["replayed"])
        self.assertEqual(report["personal_profile"], "not_opened")

    def test_service_reopens_with_no_personal_runtime(self):
        state = self.root / "state"
        state.mkdir(mode=0o700)
        boots = []
        for _ in range(2):
            result = self.launch(CORE / "local_service.py", "--state-dir", state, data=b"status\n")
            self.assertEqual(result["status"], "ok")
            self.assertEqual(result["health"]["state"], "ready")
            boots.append(result["health"]["boot_id"])
        self.assertNotEqual(*boots)

    def test_neutral_boot_does_not_import_optional_runtime(self):
        result = self.launch("-c", """
import json, sys, tempfile
sys.path.insert(0, "BOGOM-CORE/v2")
from local_core import LocalCore
def unexpected():
    raise RuntimeError("Personal callback must stay closed")
with tempfile.TemporaryDirectory() as state, LocalCore(state) as core:
    core.tick_from_launcher()
    if any(n in sys.modules for n in ("cryptography", "soul_runtime", "owner_store")):
        raise RuntimeError("Unexpected optional module at boot")
    try:
        core.open_soul_from_launcher(unexpected)
    except PermissionError as error:
        print(json.dumps([str(error), core.snapshot().state, core.panel_state_from_launcher()[-1]]))
    else:
        raise RuntimeError("Personal session opened")
""")
        self.assertEqual(result, ["personal_runtime_unavailable", "ready", False])
