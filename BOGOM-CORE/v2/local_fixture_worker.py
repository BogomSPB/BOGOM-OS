"""One fixed local calculation, available only to an opted-in trusted launcher."""
from dataclasses import dataclass
from hashlib import sha256

from boot_clock import canonical_boot_id
from local_scheduler import QUEUE_SCHEMA, Job, Scheduler, _identifier, _number

# Fixed synthetic bytes; neither request strings nor file paths are executable inputs.
FIXTURE = b"BOGOM CORE v2 / public fixture / cassette\n"
OPERATION = "fixture.sha256.v1"
WORKER_SCHEMA = QUEUE_SCHEMA + (
    """CREATE TABLE IF NOT EXISTS fixture_boot (
        id INTEGER PRIMARY KEY CHECK(id=1), boot_id TEXT NOT NULL, latest_tick INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS fixture_receipts (
        id TEXT PRIMARY KEY NOT NULL, operation TEXT NOT NULL, byte_count INTEGER NOT NULL,
        sha256 TEXT NOT NULL
    )""",
)


@dataclass(frozen=True)
class LocalWorkReceipt:
    job_id: str
    operation: str
    byte_count: int
    sha256: str


def _measure():
    return len(FIXTURE), sha256(FIXTURE).hexdigest()


class FixtureWorkQueue(Scheduler):
    """Special-purpose queue; no ordinary jobs or caller-chosen handlers."""
    def __init__(self, path, *, boot_id):
        super().__init__(path, capacity=1, schema=WORKER_SCHEMA)
        self._boot_id = boot_id

    def _epoch(self):
        try:
            return canonical_boot_id(self._boot_id())
        except (OSError, ValueError):
            return None

    def _confirm_epoch(self, db, epoch, now):
        if epoch is None:
            return False
        stored = db.execute("SELECT boot_id,latest_tick FROM fixture_boot WHERE id=1").fetchone()
        if stored is None:
            if db.execute("SELECT 1 FROM jobs LIMIT 1").fetchone():
                return False
            db.execute("INSERT INTO fixture_boot VALUES (1,?,?)", (epoch,now))
        elif stored[0] != epoch:
            if db.execute("SELECT 1 FROM jobs WHERE token IS NOT NULL").fetchone():
                return False
            db.execute("UPDATE jobs SET state='stale_boot' WHERE state='queued'")
            db.execute("UPDATE fixture_boot SET boot_id=?,latest_tick=? WHERE id=1", (epoch,now))
        elif now < stored[1]:
            return False
        else:
            db.execute("UPDATE fixture_boot SET latest_tick=? WHERE id=1", (now,))
        return True

    def submit(self, job):
        raise RuntimeError("only_fixed_job_supported")

    def reserve_next(self, **kwargs):
        raise RuntimeError("worker_owns_reservation")

    def release(self, *args, **kwargs):
        raise RuntimeError("worker_owns_completion")

    def submit_fixture(self, job_id, *, deadline, clock):
        job = Job(job_id, "owner", 0, 1, deadline)
        with self._transaction() as db:
            if not self._confirm_epoch(db, self._epoch(), _number(clock())):
                return "clock_unverified"
            return self._submit_from_db(db, job)

    def panel_pending(self, *, now):
        """Do not count old, unconfirmed or regressed clock epochs as current."""
        now = _number(now)
        epoch = self._epoch()
        if epoch is None:
            raise ValueError("panel_clock_unverified")
        with self._read_snapshot() as db:
            stored, latest, total, pending = db.execute(
                """SELECT (SELECT boot_id FROM fixture_boot WHERE id=1),
                   (SELECT latest_tick FROM fixture_boot WHERE id=1),
                   (SELECT COUNT(*) FROM jobs),
                   (SELECT COUNT(*) FROM jobs WHERE state='queued' AND deadline>?)""",
                (now,)).fetchone()
        if ((stored is None and total) or
                (stored is not None and (stored != epoch or type(latest) is not int or now < latest))):
            raise ValueError("panel_clock_unverified")
        return pending

    def receipt(self, job_id):
        with self._transaction() as db:
            row = db.execute("""SELECT f.id,f.operation,f.byte_count,f.sha256
                              FROM fixture_receipts f JOIN jobs j ON j.id=f.id
                              WHERE f.id=? AND j.state='completed' AND j.token IS NULL""",
                             (_identifier(job_id),)).fetchone()
            return None if row is None else LocalWorkReceipt(*row)

    def run_one(self, clock):
        """The result and completion share one durable transaction.

        If a process stops halfway, no external effect is left behind: the SQLite
        transaction rolls back and the pure bounded calculation can run later.
        Ordinary unfinished reservations from other executors are never touched.
        """
        with self._transaction() as db:
            now = _number(clock())
            epoch = self._epoch()
            if not self._confirm_epoch(db, epoch, now):
                return None
            ticket = self._reserve_from_db(db, now=now)
            if ticket is None:
                return None
            size, digest = _measure()
            end = _number(clock())
            if end < now or self._epoch() != epoch:
                raise RuntimeError("clock_changed_during_work")
            db.execute("UPDATE fixture_boot SET latest_tick=? WHERE id=1", (end,))
            row = db.execute("SELECT deadline FROM jobs WHERE id=?", (ticket.job_id,)).fetchone()
            if row[0] <= end:
                db.execute("UPDATE jobs SET state='expired',token=NULL WHERE id=? AND token=?",
                           (ticket.job_id, ticket.token))
                return None
            db.execute("INSERT INTO fixture_receipts VALUES (?,?,?,?)",
                       (ticket.job_id, OPERATION, size, digest))
            changed = db.execute("""UPDATE jobs SET state='completed',token=NULL
                                  WHERE id=? AND token=? AND state='reserved'""",
                                 (ticket.job_id, ticket.token)).rowcount
            if changed != 1:
                raise RuntimeError("completion_state_changed")
            return LocalWorkReceipt(ticket.job_id, OPERATION, size, digest)
