"""Private, read-only status export for a trusted local CORE launcher."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import stat
from uuid import uuid4

SCHEMA = "bogom.core.panel-status/v1"
STATES = {"starting", "ready", "degraded", "paused", "stopping"}
FILE_NAME = "panel-status.json"


def operator_snapshot(core, *, utc_now=None):
    """Snapshot an already-running CORE. Never start, tick, or authorize it."""
    state, workers, queue, soul = core.panel_state_from_launcher()
    if state not in STATES or type(soul) is not bool or any(
        type(n) is not int or not 0 <= n <= 999999 for n in (workers, queue)
    ):
        raise ValueError("panel_status_unavailable")
    now = (utc_now or (lambda: datetime.now(timezone.utc)))()
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise ValueError("panel_wall_clock_unavailable")
    stamp = now.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
    return dict(schema=SCHEMA, observed_at=stamp, state=state,
                workers=workers, queue=queue, soul=soul)


def publish_from_launcher(core, directory, *, utc_now=None):
    """Atomically publish into an existing owner-controlled directory (0700).
    
    The trusted launcher owns the parent chain and schedules calls. If commit does not happen, an
    earlier snapshot is not refreshed and expires by
    the consumer's freshness policy. No caller-supplied path is read from tasks.
    """
    return _publish(operator_snapshot(core, utc_now=utc_now), directory)


def publish_stopping_from_launcher(core, directory, *, utc_now=None):
    """Best-effort final snapshot while the launcher still owns the live lease."""
    snapshot = operator_snapshot(core, utc_now=utc_now)
    snapshot.update(state="stopping", soul=False)
    return _publish(snapshot, directory)


def _publish(snapshot, directory):
    if os.name != "posix":
        raise NotImplementedError("panel_private_atomic_dir_required")
    directory = Path(directory)
    handle = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    temp_name = ".panel-" + uuid4().hex + ".tmp"
    created = False
    try:
        info = os.fstat(handle)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise PermissionError("panel_directory_not_private")
        try:
            old = os.stat(FILE_NAME, dir_fd=handle, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            if not stat.S_ISREG(old.st_mode) or old.st_uid != os.getuid() or old.st_mode & 0o077:
                raise PermissionError("panel_existing_file_not_private")
        fd = os.open(temp_name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=handle)
        created = True
        with os.fdopen(fd, "wb") as target:
            os.fchmod(target.fileno(), 0o600)
            target.write((json.dumps(snapshot, separators=(",", ":"), sort_keys=True) + "\n").encode())
            target.flush()
            os.fsync(target.fileno())
        os.replace(temp_name, FILE_NAME, src_dir_fd=handle, dst_dir_fd=handle)
        created = False
        os.fsync(handle)
    finally:
        try:
            if created:
                os.unlink(temp_name, dir_fd=handle)
        finally:
            os.close(handle)
    return snapshot
