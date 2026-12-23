"""Сборка служебного CORE v2 без профиля, образцов речи и личного состояния."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from stage_source import FORMAT, read_manifest

ROOT = Path(__file__).resolve().parents[2]
# Состав фиксируется явно. Новые файлы в рабочей папке не попадают в поставку сами.
MODULES = """
adapt_inventory adapt_macos adapt_simulator appearance auto_adapt_boot
body_adapt_demo body_diaries body_local_pilot boot_clock capability_registry
client_boundary connector_search core_release core_version corectl device_topology
dispatcher embodiment fixture_frame_pipe install_state local_core local_execution
local_fixture_worker local_scheduler plan_calendar plan_queue local_service local_supervisor loopback_status
memory_access object_mount object_sensor_fixture panel_reader panel_refresh panel_status
presence_budget self_model self_model_demo session_context signed_release soul_foundation stage_source
virtual_turn
""".split()
FILES = tuple(sorted([f"BOGOM-CORE/v2/{name}.py" for name in MODULES] + [
    "BOGOM-MEMORY/v2/event_journal.py", "BOGOM-MEMORY/v2/retention.py",
    "BOGOM-MEMORY/v2/temporal_memory.py", "BOGOM-PACKAGES/virtual_marker_package.py",
]))


def _read_source(name):
    """Проверяем сам открытый файл до чтения и после, включая вторые имена."""
    path = ROOT / name
    if not path.is_file() or path.resolve() != path:
        raise ValueError(f"Недоступен исходник {name}")
    expected = path.lstat()
    def check(info):
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or not os.path.samestat(expected, info)
                or info.st_size != expected.st_size or info.st_mtime_ns != expected.st_mtime_ns
                or info.st_ctime_ns != expected.st_ctime_ns):
            raise ValueError(f"Недопустимый исходник {name}")
    check(expected)
    with path.open("rb") as source:
        check(os.fstat(source.fileno()))
        data = source.read()
        check(os.fstat(source.fileno()))
    check(path.lstat())
    return data


def build(destination):
    # При неподходящем источнике не оставляем частичного ZIP.
    sources = {name: _read_source(name) for name in FILES}
    destination.mkdir(mode=0o700)
    archive = destination / "source.zip"
    hashes = {}
    with ZipFile(archive, "x") as output:
        for name, data in sources.items():
            hashes[name] = hashlib.sha256(data).hexdigest()
            output.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    manifest = destination / "manifest.json"
    info = {"format": FORMAT, "files": hashes, "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest()}
    manifest.write_text(json.dumps(info, indent=2, sort_keys=True) + "\n", encoding="ascii")
    pin = hashlib.sha256(manifest.read_bytes()).hexdigest()
    read_manifest(manifest, pin)
    (destination / "pin.txt").write_text(pin + "\n", encoding="ascii")
    return pin


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="новый каталог комплекта")
    print(build(parser.parse_args().destination))
