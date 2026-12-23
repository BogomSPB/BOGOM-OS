# SPDX-License-Identifier: AGPL-3.0-only
"""Проверка общей поставки во временной среде."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
info = json.loads((root / "versions.json").read_text())
if sorted(p.name for p in root.glob("BOGOM-*") if p.is_dir()) != info["modules"]:
    raise SystemExit("Неверный состав модулей")
for name in ("README.md", "BOGOM-APP/presence-macos/build.sh", "BOGOM-INTELLIGENCE/intelligence.py"):
    if info["version"] not in (root / name).read_text():
        raise SystemExit("Проверьте версию " + name)


def run(script, *args):
    with tempfile.TemporaryDirectory() as work:
        return json.loads(subprocess.check_output(
            [sys.executable, "-E", "-s", "-S", "-B", root / script, *args], cwd=work, timeout=30))


status = run("BOGOM-CORE/v2/corectl.py", "status")
if (status["core_release"], status["core_version"], status["mode"], status["identity"]) != (
        info["version"], info["protocol"], "ready", "neutral"):
    raise SystemExit("Проверка CORE не прошла")
demo = run("BOGOM-CORE/v2/local_core.py")
if not (demo["new_boot"] and demo["durable_receipt"]["replayed"] and demo["personal_profile"] == "not_opened"):
    raise SystemExit("Ошибка перезапуска")
turns = run("BOGOM-CONNECTORS/virtual_room.py")["turns"]
if not turns or not all(t["accepted"] for t in turns):
    raise SystemExit("Ошибка подключения")
print("BOGOM OS", info["version"], "OK", len(turns))
