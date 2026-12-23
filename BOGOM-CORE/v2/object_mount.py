"""One local object passport on a trusted launcher's private, one-shot pipe."""
import json
import os
from pathlib import Path
import re
import select
import sqlite3
import time

from body_diaries import Body, BodyDiaries, BODY_SCHEMA
from embodiment import CHECKED_CAPABILITIES
from install_state import StateIncompatible, inspect_store

SCHEMA = "bogom.core.object-passport/v1"
LIMIT = 3072
WAIT = 0.5
_FIELDS = {"schema", "object_id", "kind", "world", "revision", "interfaces"}
_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}", re.ASCII)


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate passport field")
        result[key] = value
    return result


def decode_passport(data):
    """Identifiers are provisioned by the trusted host, not inferred from a model."""
    if type(data) is not bytes or not 1 <= len(data) <= LIMIT or b"\n" in data:
        raise ValueError("invalid passport length")
    obj = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_pairs)
    if type(obj) is not dict or set(obj) != _FIELDS or obj["schema"] != SCHEMA:
        raise ValueError("unknown passport fields or version")
    identifiers = [obj[key] for key in ("object_id", "kind", "world", "revision")]
    interfaces = obj["interfaces"]
    if (type(interfaces) is not list or len(interfaces) > 24 or
            not all(type(v) is str and _LABEL.fullmatch(v) for v in identifiers + interfaces) or
            len(set(interfaces)) != len(interfaces)):
        raise ValueError("invalid passport identifiers")
    return Body(*identifiers, tuple(sorted(interfaces)))


def _read(fd):
    end = time.monotonic() + WAIT
    buf = bytearray()
    while len(buf) <= LIMIT:
        left = end - time.monotonic()
        if left <= 0 or not select.select([fd], [], [], left)[0]:
            raise TimeoutError("object passport did not close")
        chunk = os.read(fd, LIMIT + 1 - len(buf))
        if not chunk:
            return bytes(buf)
        buf.extend(chunk)
    raise ValueError("oversized passport")


class ObjectMount:
    """A local identity/diary transition only; metadata never enables a capability."""
    def __init__(self, state_dir, fd=None, presence_fd=None, *, report_attachment=None):
        self._root = Path(state_dir)
        self._fd = fd
        self._presence_fd = presence_fd
        self._status = {"state": "not_supplied" if fd is None else "pending",
                        "device_verified": False, "interfaces_enabled": 0,
                        "presence": "unmonitored" if presence_fd is None else "pending"}
        self._attempted = False
        self._interfaces = ()
        self._report_attachment = report_attachment

    def _close_passport(self):
        if self._fd is not None:
            fd, self._fd = self._fd, None
            os.close(fd)

    def close(self):
        self._close_passport()
        if self._presence_fd is not None:
            fd, self._presence_fd = self._presence_fd, None
            os.close(fd)
            self._lose_presence()

    def _lose_presence(self):
        self._status["presence"] = "lost"
        if self._status["state"] in {"pending", "bound_by_launcher"}:
            self._status["state"] = "detached"
            for key in ("object_id", "kind", "world", "diary_session", "interfaces_declared"):
                self._status.pop(key, None)

    def check_presence(self):
        if self._presence_fd is None:
            return self._status["presence"] != "lost"
        # This pipe carries no bytes. Readability (data or closure) ends the lease.
        try:
            ended = bool(select.select([self._presence_fd], [], [], 0)[0])
        except OSError:
            ended = True
        if not ended:
            self._status["presence"] = "launcher_channel_open"
            return True
        self._lose_presence()
        return False

    def start_when_ready(self):
        live = self.check_presence()
        if self._attempted or self._fd is None:
            return
        self._attempted = True
        if not live:
            self._close_passport()
            return
        try:
            body = decode_passport(_read(self._fd))
        except TimeoutError:
            self._status["state"] = "passport_timeout"
            return
        except (OSError, ValueError, RecursionError):
            self._status["state"] = "passport_rejected"
            return
        finally:
            self._close_passport()
        if not self.check_presence():
            return
        path = self._root / "object-diaries.sqlite3"
        try:
            inspect_store(path, BODY_SCHEMA)
            db = BodyDiaries(path)
            path.chmod(0o600)
            previous = db.active_snapshot()
            session = db.enter(body, expected=previous["session"] if previous else 0,
                               tick=db.latest_fixture_tick() + 1)
        except (ValueError, PermissionError):
            self._status["state"] = "identity_conflict"
            return
        except (OSError, sqlite3.Error, StateIncompatible):
            self._status["state"] = "diary_unavailable"
            return
        self._interfaces = body.capabilities
        self._status.update(state="bound_by_launcher", object_id=body.body_id, kind=body.kind,
                            world=body.world, diary_session=session,
                            interfaces_declared=len(body.capabilities))
        if self._report_attachment is not None and self._status["presence"] == "launcher_channel_open":
            interfaces = tuple(name for name in body.capabilities if name in CHECKED_CAPABILITIES)
            self._report_attachment(kind="avatar" if body.kind == "avatar" else "device",
                                    body_id=body.body_id, capabilities=interfaces, presence=self.check_presence)

    def sensor_binding(self):
        self.check_presence()
        if (self._status["state"] == "bound_by_launcher" and
                self._status["presence"] == "launcher_channel_open"):
            return self._status["object_id"], self._status["diary_session"], self._interfaces
        return None

    def status(self):
        self.check_presence()
        return dict(self._status)
