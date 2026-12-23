"""Private state-directory lease and read-only compatibility checks."""
from contextlib import closing
import fcntl
import os
from pathlib import Path
import re
import sqlite3
import stat
from tempfile import TemporaryDirectory

SCHEMA_VERSION = 1


class InstallationBusy(RuntimeError):
    pass


class StateIncompatible(RuntimeError):
    pass


class InstallationLease:
    """Cooperating processes only; the stable marker file is never removed."""
    def __init__(self, path):
        root = Path(path)
        root_stat = root.lstat()
        if (not stat.S_ISDIR(root_stat.st_mode) or root_stat.st_uid != os.getuid()
                or stat.S_IMODE(root_stat.st_mode) & 0o077):
            raise StateIncompatible("private_state_directory_required")
        lock_path = root / ".core.lock"
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            st = os.fstat(fd)
            if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1
                    or stat.S_IMODE(st.st_mode) & 0o077):
                raise StateIncompatible("invalid_lock_marker")
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise InstallationBusy("installation_busy") from None
        except BaseException:
            os.close(fd)
            raise
        self._fd = fd

    def close(self):
        if self._fd is not None:
            fd, self._fd = self._fd, None
            os.close(fd)


def _definition(sql):
    sql = re.sub(r"\bIF\s+NOT\s+EXISTS\s+", "", sql, flags=re.IGNORECASE)
    return "".join(sql.split()).lower()


def _schema(db):
    return {name: (typ, _definition(sql)) for typ,name,sql in db.execute(
        "SELECT type,name,sql FROM sqlite_master WHERE name NOT GLOB 'sqlite_*' ORDER BY name"
    )}


def inspect_store(path, definitions):
    """Check original bytes before constructing either store.

    Legacy v0 is accepted only for an exact known schema, never by version
    number alone. Unknown nonempty or empty existing databases are refused.
    """
    for p in (path, *[path.with_name(path.name + s) for s in ("-journal", "-wal", "-shm")]):
        if p.is_symlink() or (p.exists() and not p.is_file()):
            raise StateIncompatible("invalid_state_file")
        if p.exists() and (p.stat().st_nlink != 1 or p.stat().st_uid != os.getuid()):
            raise StateIncompatible("state_file_not_owned")
    if not path.exists():
        if any(path.with_name(path.name + suffix).exists() for suffix in ("-journal", "-wal", "-shm")):
            raise StateIncompatible("orphaned_state_sidecar")
        return
    try:
        with closing(sqlite3.connect(":memory:")) as template:
            for definition in definitions:
                template.execute(definition)
            expected = _schema(template)
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, SCHEMA_VERSION) or _schema(db) != expected:
                raise StateIncompatible("unsupported_state_schema")
            # Schema reads can succeed while a receipt table or index page is
            # unreadable. Check the existing snapshot before either store is
            # opened for writing, and never attempt repair on startup.
            try:
                first_problem = db.execute("PRAGMA integrity_check(1)").fetchone()
            except sqlite3.Error:
                raise StateIncompatible("state_integrity_failed") from None
            if first_problem != ("ok",):
                raise StateIncompatible("state_integrity_failed")
    except sqlite3.Error:
        raise StateIncompatible("state_unreadable") from None


def open_store(path, definitions, factory):
    """Called under the installation lease after inspecting BOTH existing stores.

    Initialize a missing database privately on the same filesystem. A crash
    before rename can leave a scratch directory, never a partial live schema.
    The factory only initializes empty tables and closes its connections.
    """
    if not path.exists():
        with TemporaryDirectory(prefix=".core-init-", dir=path.parent) as scratch:
            pending = Path(scratch) / path.name
            factory(pending)
            if not pending.is_file() or set(Path(scratch).iterdir()) != {pending}:
                raise StateIncompatible("initialization_incomplete")
            inspect_store(pending, definitions)
            # All writers cooperate via InstallationLease. Never adopt an
            # unexpected file or journal that appeared during preparation.
            inspect_store(path, definitions)
            if path.exists():
                raise StateIncompatible("state_changed_during_initialization")
            pending.rename(path)
    return factory(path)
