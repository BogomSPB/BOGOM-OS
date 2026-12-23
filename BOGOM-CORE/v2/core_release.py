"""Локальная установка и запуск нейтрального CORE в личном каталоге."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import select
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from zipfile import BadZipFile

from install_state import InstallationLease
import signed_release
from stage_source import HEX, MAX_FILE, read_manifest, stage

SERVICE = Path("BOGOM-CORE/v2/local_service.py")
STATE_FILES = {name + suffix for name in ("operations.sqlite3", "queue.sqlite3")
               for suffix in ("", "-journal", "-wal", "-shm")}


def _pin(value):
    if not isinstance(value, str) or not HEX.fullmatch(value):
        raise ValueError("invalid_release_id")
    return value


def selected(root):
    path = root / "selection.json"
    if path.is_symlink():
        raise ValueError("invalid_selection")
    if not path.exists():
        return None
    if not path.is_file():
        raise ValueError("invalid_selection")
    with path.open("rb") as stream:
        data = signed_release.decode(stream.read(signed_release.LIMIT + 1))
    if set(data) not in ({"active", "previous"}, {"active", "previous", "signed"}):
        raise ValueError("invalid_selection")
    _pin(data["active"])
    if data["previous"] is not None:
        _pin(data["previous"])
    if "signed" in data:
        signed_release.validate(data)
    return data


def _sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _select(root, data):
    with tempfile.NamedTemporaryFile(dir=root, mode="w", delete=False) as out:
        json.dump(data, out)
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name, root / "selection.json")
    _sync_directory(root)
    return data


def _slot(root, pin):
    return root / ("release-" + _pin(pin))


def _verified_tree(slot, pin):
    if slot.is_symlink() or any((slot / name).is_symlink() for name in ("src", "manifest.json")):
        raise ValueError("invalid_release_directory")
    manifest = read_manifest(slot / "manifest.json", pin)
    expected = manifest["files"]
    tree = slot / "src"
    found = set()
    for path in tree.rglob("*"):
        mode = path.lstat().st_mode
        if stat.S_ISDIR(mode):
            continue
        name = path.relative_to(tree).as_posix()
        if (not stat.S_ISREG(mode) or name not in expected or path.stat().st_size > MAX_FILE
                or hashlib.sha256(path.read_bytes()).hexdigest() != expected[name]):
            raise ValueError("installed_source_changed")
        found.add(name)
    if found != expected.keys() or SERVICE.as_posix() not in found:
        raise ValueError("incomplete_release")
    return tree


def _service(tree, state):
    return [sys.executable, "-E", "-s", "-B", str(tree / SERVICE), "--state-dir", str(state)]


def _initialization_scratch(path):
    """Recognize only private scratch left by install_state.open_store.

    The caller holds InstallationLease. Never copy, open as live state, or
    remove these files. Unknown entries must still stop a release change.
    """
    if not re.fullmatch(r"\.core-init-[a-z0-9_]{8}", path.name):
        return False
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o700):
        return False
    names = set()
    for entry in path.iterdir():
        if entry.name not in STATE_FILES:
            return False
        info = entry.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
            return False
        names.add(entry.name)
    # Initialization creates a single database, possibly with SQLite sidecars.
    stores = {name.partition("-")[0] for name in names}
    return not names or (len(stores) == 1 and stores <= names)


def _preflight(tree, state, trial):
    for path in state.iterdir():
        if path.name == ".core.lock" or _initialization_scratch(path):
            continue
        if path.name not in STATE_FILES or not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError("unexpected_neutral_state")
        shutil.copyfile(path, trial / path.name)
    check = subprocess.run(_service(tree, trial), cwd=tree, input=b"status\n",
                           capture_output=True, timeout=30)
    if check.returncode or json.loads(check.stdout)["health"]["state"] != "ready":
        raise RuntimeError("release_incompatible_with_state")


def change(root, args, current, *, minimum=None):
    approved = None
    if args.command == "rollback":
        if not current or not current["previous"]:
            raise ValueError("no_previous_release")
        pin = current["previous"]
        if "signed" in current:
            approved = signed_release.rollback(current)
    else:
        pin = _pin(args.pin)
        if args.command == "install-signed":
            with args.ticket.open("rb") as stream:
                ticket = signed_release.decode(stream.read(signed_release.LIMIT + 1))
            approved = signed_release.approve(current, ticket, pin, args.trust_key, args.trust_floor)
            if minimum is not None and approved["signed"]["active"]["sequence"] < minimum:
                raise ValueError("release_too_old")
        elif current and "signed" in current:
            raise ValueError("signed_release_required")
        slot = _slot(root, pin)
        with tempfile.TemporaryDirectory(dir=root) as temporary:
            work = Path(temporary)
            stage(args.archive, args.manifest, pin, work / "src")
            shutil.copyfile(args.manifest, work / "manifest.json")
            _verified_tree(work, pin)
            if not slot.exists():
                for path in work.rglob("*"):
                    if path.is_file():
                        with path.open("rb") as f:
                            os.fsync(f.fileno())
                for directory, _, _ in os.walk(work, topdown=False):
                    _sync_directory(directory)
                os.rename(work, slot)
                _sync_directory(root)
    tree = _verified_tree(_slot(root, pin), pin)
    state = root / "state"
    state.mkdir(mode=0o700, exist_ok=True)
    with closing(InstallationLease(state)), tempfile.TemporaryDirectory(dir=root) as trial:
        _preflight(tree, state, Path(trial))
        if approved is not None:
            signed_release.validate(approved)
            return current if current == approved else _select(root, approved)
        if current and current["active"] == pin:
            return current
        return _select(root, {"active": pin, "previous": current["active"] if current else None})


def _read_health(stream, timeout):
    """Ограничение действует на весь ответ, в том числе на обрыв посреди строки."""
    deadline = time.monotonic() + timeout
    data = bytearray()
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([stream], [], [], remaining)[0]:
            raise RuntimeError("core_status_timeout")
        chunk = os.read(stream.fileno(), 8192)
        if not chunk:
            raise RuntimeError("core_status_closed")
        data.extend(chunk)
        if len(data) > 8192:
            raise RuntimeError("core_status_oversize")
        if b"\n" in chunk:
            break
    response = json.loads(data)
    if not isinstance(response, dict) or response.get("status") != "ok":
        raise RuntimeError("core_status_invalid")
    health = response.get("health")
    if (not isinstance(health, dict) or not isinstance(health.get("boot_id"), str)
            or not health["boot_id"] or type(health.get("uptime")) is not int
            or health.get("state") not in ("ready", "degraded", "paused", "needs_reconciliation")
            or (health["state"] == "ready" and type(health.get("heartbeat_at")) is not int)):
        raise RuntimeError("core_health_invalid")
    return health


def _check_progress(previous, current):
    if current["boot_id"] != previous["boot_id"] or current["uptime"] < previous["uptime"]:
        raise RuntimeError("core_process_changed")
    if (current["state"] == previous["state"] == "ready"
            and current["heartbeat_at"] <= previous["heartbeat_at"]):
        raise RuntimeError("core_heartbeat_stalled")


def _watch(child, health, stopping):
    """Опрашивает закрытую трубу. В журнал уходит только состояние и счётчик времени."""
    last_log = health["uptime"]
    while True:
        try:
            return child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            if stopping():
                return 0
        child.stdin.write(b"status\n")
        child.stdin.flush()
        current = _read_health(child.stdout, timeout=10)
        _check_progress(health, current)
        if current["state"] != health["state"] or current["uptime"] - last_log >= 300:
            last_log = current["uptime"]
            print(json.dumps({"state": current["state"], "uptime": last_log}), flush=True)
        health = current


def run(root, current, *, status_dir=None, supervise=False):
    if not current:
        raise ValueError("no_active_release")
    tree = _verified_tree(_slot(root, current["active"]), current["active"])
    # Тело может не иметь ни экрана, ни терминала. Служба получает закрытый канал.
    command = _service(tree, root / "state")
    if status_dir is not None:
        command.extend(["--panel-dir", str(status_dir.resolve(strict=True))])
    with subprocess.Popen(command, cwd=tree, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as child:
        stopping = False

        def stop(*_):
            nonlocal stopping
            stopping = True
            child.terminate()

        handlers = {sig: signal.signal(sig, stop) for sig in (signal.SIGTERM, signal.SIGINT)}
        try:
            child.stdin.write(b"status\n")
            child.stdin.flush()
            health = _read_health(child.stdout, timeout=30)
            if health["state"] != "ready":
                raise RuntimeError("core_not_ready")
            print(json.dumps({"active": current["active"], "health": health}), flush=True)
            if supervise:
                return _watch(child, health, lambda: stopping)
            return child.wait()
        except (BrokenPipeError, RuntimeError):
            if stopping:
                return 0
            raise
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
            for sig, previous in handlers.items():
                signal.signal(sig, previous)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="личный каталог установки")
    parser.add_argument("--policy", type=Path, help="отдельный доверенный ключ и минимум версии")
    commands = parser.add_subparsers(dest="command", required=True)
    install = commands.add_parser("install")
    install.add_argument("archive", type=Path)
    install.add_argument("manifest", type=Path)
    install.add_argument("pin", help="ожидаемый SHA-256 файла manifest")
    trusted = commands.add_parser("install-signed")
    trusted.add_argument("archive", type=Path)
    trusted.add_argument("manifest", type=Path)
    trusted.add_argument("pin")
    trusted.add_argument("ticket", type=Path)
    trusted.add_argument("--trust-key", help="независимо проверенный открытый ключ Ed25519 в hex")
    trusted.add_argument("--trust-floor", type=int, help="минимальный номер при первичной настройке")
    commands.add_parser("rollback")
    runner = commands.add_parser("run")
    runner.add_argument("--status-dir", type=Path, help="приватный каталог для текущего состояния службы")
    runner.add_argument("--supervise", action="store_true", help="проверять ответы ядра для системного перезапуска")
    args = parser.parse_args()
    root = args.root.absolute()
    try:
        root.mkdir(mode=0o700, exist_ok=True)
        with closing(InstallationLease(root)):
            current = selected(root)
            minimum = signed_release.external_policy(args.policy, current, args) if args.policy else None
            if args.command == "run":
                return run(root, current, status_dir=args.status_dir, supervise=args.supervise)
            result = change(root, args, current, minimum=minimum)
            print(json.dumps(result, sort_keys=True))
    except (OSError, ValueError, RuntimeError, BadZipFile, subprocess.TimeoutExpired, ImportError) as exc:
        parser.exit(2, f"CORE: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
