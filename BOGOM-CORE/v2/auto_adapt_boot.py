"""Фоновая инвентаризация при запуске и при смене подключённых устройств."""
import os
import json
import math
from pathlib import Path
import re
import select
import signal
import subprocess
import sys
import time

from adapt_inventory import snapshot
from connector_search import local_candidates
from device_topology import LIMIT, topology

WORKER = Path(__file__).resolve()
INVENTORY_SECONDS = 30  # macOS has two individually bounded profiler queries.
CHANGE_CHECK_SECONDS = 5
FULL_CHECK_SECONDS = 120
CAMERA_HINTS = {b"unknown\n": "unknown", b"none_observed\n": "none_observed", b"observed\n": "observed"}
CONNECTORS = {("audio.capture", "sounddevice"), ("audio.playback", "afplay"),
              ("vision.observe", "avfoundation"), ("vision.observe", "video4linux2")}


def camera_hint(visible):
    platform = visible["platform"]
    linux = visible["visible_candidates"]
    mac = visible.get("macos_metadata") or {}
    count = (linux.get("camera_nodes") if platform == "Linux"
             else mac.get("camera_entries") if platform == "Darwin" else None)
    return "unknown" if count is None else "observed" if count else "none_observed"


def _worker_result(data, *, connectors):
    """Принять короткую запись фонового процесса, включая формат разовой проверки."""
    devices = {"usb": None, "displays": None}
    if data in CAMERA_HINTS:
        return CAMERA_HINTS[data], ({}, devices, None)
    if not connectors:
        raise ValueError("unexpected worker output")
    summary = json.loads(data)
    hint, candidates = summary["camera_hint"], summary["candidates"]
    if (hint not in CAMERA_HINTS.values() or not isinstance(candidates, dict)
            or any(item not in CONNECTORS for item in candidates.items())):
        raise ValueError("invalid inventory")
    if "signature" not in summary and "devices" not in summary:
        return hint, (candidates, devices, None)
    devices, signature = summary["devices"], summary["signature"]
    if (not isinstance(devices, dict) or devices.keys() != {"usb", "displays"}
            or any(n is not None and (type(n) is not int or not 0 <= n <= LIMIT)
                   for n in devices.values())
            or not isinstance(signature, str) or not re.fullmatch(r"[a-f0-9]{64}", signature)):
        raise ValueError("invalid topology")
    return hint, (candidates, devices, signature)


def _connector_report(previous=None, wait_seconds=0):
    """Фоновый наблюдатель спит между дешёвыми сверками, не задерживая такты CORE."""
    deadline = time.monotonic() + wait_seconds
    devices, signature = topology()
    while previous == signature:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(min(CHANGE_CHECK_SECONDS, remaining))
        devices, signature = topology()
    visible = snapshot()
    return {"camera_hint": camera_hint(visible), "candidates": local_candidates(visible),
            "devices": devices, "signature": signature}


class AutoAdaptBoot:
    def __init__(self, fixture=None, *, search_connectors=False, monitor_changes=False):
        self._fixture = fixture
        self._inventory = "pending"
        self._camera = "unknown"
        self._source = "not_supplied"
        self._process = None
        self._deadline = None
        self._reported_hint = None
        self._search_connectors = search_connectors
        self._candidates = {}
        self._monitor = monitor_changes and search_connectors
        self._closed = False
        self._fixture_started = False
        self._next_check = self._next_full = 0
        self._signature = None
        self._devices = {"usb": None, "displays": None}
        self._changes = 0
        self._row = None

    def start_when_ready(self):
        if self._closed:
            return
        if self._process is not None:
            self._poll()
            return
        now = time.monotonic()
        if self._inventory != "pending" and (not self._monitor or now < self._next_check):
            return
        previous = self._signature if self._monitor and now < self._next_full else None
        self._reported_hint = self._row = None
        wait_seconds = 0
        try:
            command = [sys.executable, "-E", "-s", "-B", str(WORKER)]
            if self._search_connectors:
                command.append("--connectors")
                if previous:
                    wait_seconds = math.ceil(self._next_full - now)
                    command.extend(["--since", previous, str(wait_seconds)])
            self._process = subprocess.Popen(
                command, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
            self._deadline = time.monotonic() + wait_seconds + INVENTORY_SECONDS
        except OSError:
            self._unavailable()
        if self._fixture is not None and not self._fixture_started:
            self._fixture_started = True
            self._source = self._fixture.boot_from_supplied_source()

    def _unavailable(self):
        self._inventory = "unavailable"
        self._signature = None
        self._camera = "unknown"
        self._devices = {"usb": None, "displays": None}
        self._candidates = {}
        self._next_check = time.monotonic() + INVENTORY_SECONDS

    def _poll(self):
        proc = self._process
        if proc is None:
            return
        if self._reported_hint is None and select.select([proc.stdout], [], [], 0)[0]:
            # One atomic record means snapshot returned and joined its own children.
            data = os.read(proc.stdout.fileno(), 2048)
            try:
                self._reported_hint, self._row = _worker_result(data, connectors=self._search_connectors)
            except (KeyError, TypeError, ValueError, RecursionError):
                # EOF before a result can mean a crashed worker with a live profiler.
                # Keep the group leader unreaped until close() signals its whole group.
                self._stop_worker()
                self._unavailable()
                return
        code = proc.poll() if self._reported_hint is not None else None
        if code is None:
            if time.monotonic() >= self._deadline:
                self._stop_worker()
                self._unavailable()
            return
        if code:
            self._unavailable()
        else:
            self._inventory = "done"
            self._camera = self._reported_hint
            self._candidates, devices, signature = self._row
            comparable = all((devices[k] is None) == (self._devices[k] is None) for k in devices)
            if comparable and signature and self._signature and self._signature != signature:
                self._changes += 1
            self._devices, self._signature = devices, signature
            self._next_full = time.monotonic() + FULL_CHECK_SECONDS
        if code == 0:
            self._next_check = time.monotonic() + CHANGE_CHECK_SECONDS
        proc.stdout.close()
        self._process = None

    def close(self):
        self._closed = True
        self._stop_worker()

    def _stop_worker(self):
        proc, self._process = self._process, None
        if self._inventory == "pending":
            self._inventory = "unavailable"
        if proc is not None:
            try:
                # The worker and its system_profiler child share an isolated process group.
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            except PermissionError as denied:
                # На macOS вывод может закрыться чуть раньше, чем станет
                # доступен код выхода. Одного poll() в этот момент недостаточно.
                try:
                    proc.wait(timeout=.1)
                except subprocess.TimeoutExpired:
                    # Отказ в доступе к ещё живому процессу нельзя принять
                    # за успешную остановку или ждать бесконечно в finally.
                    self._process = proc
                    raise denied from None
                try:
                    os.killpg(proc.pid, 0)
                except ProcessLookupError:
                    pass
                else:
                    raise
            finally:
                if self._process is not proc:
                    proc.wait()
                    proc.stdout.close()

    def status(self):
        self._poll()
        source = self._source
        if source == "fixture_verified":
            source = self._fixture.boot_source_status()
        report = {"inventory": self._inventory, "camera_hint": self._camera,
                  "source": source, "real_device_opened": False}
        if self._search_connectors:
            report["candidates"] = dict(self._candidates) if self._inventory == "done" else {}
        if self._monitor:
            report["device_watch"] = {**self._devices, "observed_changes": self._changes}
        return report


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--connectors"]:
        result = json.dumps(_connector_report())
    elif (len(args) == 4 and args[:2] == ["--connectors", "--since"]
          and re.fullmatch(r"[a-f0-9]{64}", args[2])
          and re.fullmatch(r"[0-9]{1,3}", args[3]) and int(args[3]) <= FULL_CHECK_SECONDS):
        result = json.dumps(_connector_report(args[2], int(args[3])))
    elif args:
        raise SystemExit(2)
    else:
        result = camera_hint(snapshot())
    os.write(1, (result + "\n").encode("ascii"))
