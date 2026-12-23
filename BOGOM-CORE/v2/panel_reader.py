"""Read a private CORE status snapshot without opening the installation."""
from datetime import datetime, timezone
import json
import os
import re
import stat

from panel_status import FILE_NAME, SCHEMA, STATES

MAX_BYTES = 2048
MAX_AGE = 20
MAX_FUTURE = 2
FIELDS = {"schema", "observed_at", "state", "workers", "queue", "soul"}
STAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z")


def _unique_pairs(pairs):
    record = {}
    for key, value in pairs:
        if key in record:
            raise ValueError("duplicate_field")
        record[key] = value
    return record


def _private(info, mode):
    return info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == mode


def _read(directory):
    parent = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        if not _private(os.fstat(parent), 0o700):
            raise PermissionError
        fd = os.open(FILE_NAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or not _private(info, 0o600) or not 0 < info.st_size <= MAX_BYTES):
                raise ValueError("invalid_snapshot_file")
            return stream.read(MAX_BYTES + 1)
    finally:
        os.close(parent)


def read_panel_status(directory, *, now=None):
    """Only a fresh, complete snapshot carries status data to the caller."""
    now = datetime.now(timezone.utc) if now is None else now
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise ValueError("panel_reader_clock_unavailable")
    try:
        packet = _read(directory)
        if len(packet) > MAX_BYTES:
            raise ValueError("invalid_snapshot_size")
        row = json.loads(packet.decode("utf-8"), object_pairs_hook=_unique_pairs)
        if (type(row) is not dict or set(row) != FIELDS or row["schema"] != SCHEMA
                or type(row["state"]) is not str or row["state"] not in STATES
                or type(row["soul"]) is not bool
                or any(type(row[key]) is not int or not 0 <= row[key] <= 999999
                       for key in ("queue", "workers"))
                or type(row["observed_at"]) is not str or not STAMP.fullmatch(row["observed_at"])):
            raise ValueError("invalid_snapshot")
        observed = datetime.fromisoformat(row["observed_at"])
    except FileNotFoundError:
        return {"kind": "absent"}
    except (OSError, ValueError, RecursionError):
        return {"kind": "invalid"}
    age = (now - observed).total_seconds()
    if age < -MAX_FUTURE:
        return {"kind": "invalid"}
    if age > MAX_AGE:
        return {"kind": "stale"}
    return {"kind": "fresh", "snapshot": row}
