"""Persistent single-worker scheduling of local, inert job identifiers.

The scheduler does not execute or authorize actions. Its methods are for a
trusted local adapter, not for untrusted events or direct external clients.
"""
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
import re
import sqlite3
from uuid import uuid4

_CLASSES = {"owner": 0, "autonomy": 1, "practice": 2}
_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
_MAX = (1 << 63) - 1

QUEUE_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS control (id INTEGER PRIMARY KEY CHECK(id=1), paused INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS signals (id TEXT PRIMARY KEY NOT NULL)",
    """CREATE TABLE IF NOT EXISTS jobs (
        seq INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, lane INTEGER NOT NULL,
        rank INTEGER NOT NULL, units INTEGER NOT NULL, deadline INTEGER NOT NULL,
        prerequisite TEXT, state TEXT NOT NULL, token TEXT
    )""",
    "CREATE UNIQUE INDEX IF NOT EXISTS only_one_reservation ON jobs ((1)) WHERE token IS NOT NULL",
)



def _identifier(value):
    if type(value) is not str or not _ID.fullmatch(value):
        raise ValueError("invalid_identifier")
    return value


def _number(value, minimum=0):
    if type(value) is not int or not minimum <= value <= _MAX:
        raise ValueError("invalid_number")
    return value


@dataclass(frozen=True)
class Job:
    id: str
    lane: str
    rank: int
    units: int
    deadline: int
    prerequisite: str | None = None

    def __post_init__(self):
        _identifier(self.id)
        if type(self.lane) is not str or self.lane not in _CLASSES:
            raise ValueError("invalid_lane")
        _number(self.rank)
        _number(self.units, 1)
        _number(self.deadline, 1)
        if self.prerequisite is not None:
            _identifier(self.prerequisite)


@dataclass(frozen=True)
class Reservation:
    job_id: str
    token: str
    units: int


class Scheduler:
    """One durable reservation; no reclaim solely because a lease looks old."""
    def __init__(self, path, *, capacity, schema=QUEUE_SCHEMA):
        self._capacity = _number(capacity, 1)
        self._path = path
        with self._transaction() as db:
            for sql in schema:
                db.execute(sql)
            db.execute("INSERT OR IGNORE INTO control VALUES (1, 0)")

    @contextmanager
    def _transaction(self):
        with closing(sqlite3.connect(self._path,timeout=5)) as db, db:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            yield db

    def submit(self, job):
        """An identical retry returns the saved state; it never reopens a job."""
        if type(job) is not Job:
            raise TypeError("expected_job")
        with self._transaction() as db:
            return self._submit_from_db(db, job)

    def _submit_from_db(self, db, job):
        fields = (_CLASSES[job.lane],job.rank,job.units,job.deadline,job.prerequisite)
        row = db.execute(
            "SELECT lane,rank,units,deadline,prerequisite,state FROM jobs WHERE id=?", (job.id,)
        ).fetchone()
        if row:
            return row[-1] if row[:-1] == fields else "id_conflict"
        db.execute("INSERT INTO jobs (id,lane,rank,units,deadline,prerequisite,state) "
                   "VALUES (?,?,?,?,?,?,'queued')", (job.id,*fields))
        return "queued"

    def record_prerequisite(self, signal_id):
        """Record a verified, unique event; it changes eligibility, not authority."""
        with self._transaction() as db:
            db.execute("INSERT OR IGNORE INTO signals VALUES (?)", (_identifier(signal_id),))

    def pause(self, value):
        if type(value) is not bool:
            raise ValueError("invalid_pause")
        with self._transaction() as db:
            db.execute("UPDATE control SET paused=? WHERE id=1", (int(value),))

    def state(self, job_id):
        with self._transaction() as db:
            row = db.execute("SELECT state FROM jobs WHERE id=?", (_identifier(job_id),)).fetchone()
        return row[0] if row else None

    def observe(self):
        """Read scheduling controls without releasing or reserving any work."""
        with closing(sqlite3.connect(self._path, timeout=5)) as db:
            row = db.execute(
                "SELECT paused, EXISTS(SELECT 1 FROM jobs WHERE token IS NOT NULL) "
                "FROM control WHERE id=1"
            ).fetchone()
            if row is None or any(v not in (0, 1) for v in row):
                raise sqlite3.DatabaseError("invalid scheduler state")
            return bool(row[0]), bool(row[1])

    def _read_snapshot(self):
        return closing(sqlite3.connect(Path(self._path).resolve().as_uri() + "?mode=ro",
                                       uri=True, timeout=1))

    def panel_pending(self, *, now):
        """Count waiting non-expired records, not eligibility or dispatch rights."""
        now = _number(now)
        with self._read_snapshot() as db:
            return db.execute("SELECT COUNT(*) FROM jobs WHERE state='queued' AND deadline>?",
                              (now,)).fetchone()[0]

    def cancel(self, job_id):
        with self._transaction() as db:
            db.execute("""UPDATE jobs SET state=CASE state
                         WHEN 'queued' THEN 'cancelled' WHEN 'reserved' THEN 'cancelling' END
                         WHERE id=? AND state IN ('queued','reserved')""", (_identifier(job_id),))

    def reserve_next(self, *, now, allow_autonomy=False, allow_practice=False):
        _number(now)
        if type(allow_autonomy) is not bool or type(allow_practice) is not bool:
            raise ValueError("invalid_permission")
        with self._transaction() as db:
            return self._reserve_from_db(db, now=now, allow_autonomy=allow_autonomy,
                                         allow_practice=allow_practice)

    def _reserve_from_db(self, db, *, now, allow_autonomy=False, allow_practice=False):
        """Share atomic admission with the opt-in fixed local worker."""
        db.execute("UPDATE jobs SET state='expired' WHERE deadline<=? AND state='queued'", (now,))
        db.execute("UPDATE jobs SET state='expiring' WHERE deadline<=? AND state='reserved'", (now,))
        if db.execute("SELECT paused FROM control WHERE id=1").fetchone()[0]:
            return None
        if db.execute("SELECT 1 FROM jobs WHERE token IS NOT NULL").fetchone():
            return None
        row = db.execute("""
            SELECT id,units FROM jobs WHERE state='queued' AND units<=?
            AND (lane=0 OR (lane=1 AND ?) OR (lane=2 AND ?))
            AND (prerequisite IS NULL OR EXISTS (SELECT 1 FROM signals WHERE signals.id=jobs.prerequisite))
            ORDER BY lane,rank,seq LIMIT 1
        """, (self._capacity,allow_autonomy,allow_practice)).fetchone()
        if row is None:
            return None
        token = uuid4().hex
        db.execute("UPDATE jobs SET state='reserved',token=? WHERE id=?", (token,row[0]))
        return Reservation(row[0],token,row[1])

    def release(self, reservation, *, safe_outcome, now):
        """Confirm safe boundary; never release it on clock expiry alone.

        `safe_outcome` is a trusted caller's result for synthetic/local work.
        No actual actuator outcome or new execution permission is inferred.
        """
        _number(now)
        if type(reservation) is not Reservation or safe_outcome not in ("completed","failed"):
            raise ValueError("invalid_release")
        with self._transaction() as db:
            row = db.execute("SELECT state,deadline,units FROM jobs WHERE id=? AND token=?",
                             (reservation.job_id,reservation.token)).fetchone()
            if row is None or row[2] != reservation.units:
                return False
            state,deadline,_ = row
            if state == "cancelling":
                final = "cancelled"
            elif state == "expiring" or deadline <= now:
                final = "expired"
            else:
                final = safe_outcome
            db.execute("UPDATE jobs SET state=?,token=NULL WHERE id=? AND token=?",
                       (final,reservation.job_id,reservation.token))
            return True
