"""Scoped local read-only execution and durable, content-free receipts."""
from contextlib import closing
from dataclasses import dataclass
import hashlib
import json
import sqlite3

from dispatcher import AcceptedRequest, DispatchError, LocalContext, dispatch

_OP = "core.status"
_PROVIDER = "shared/builtin:core.status"
_MODES = frozenset({"ready", "safe_mode"})
OPERATION_SCHEMA = ("""
            CREATE TABLE IF NOT EXISTS operations (
                id TEXT PRIMARY KEY NOT NULL,
                fingerprint TEXT NOT NULL,
                state TEXT NOT NULL CHECK(state IN ('running','completed','failed')),
                detail TEXT
            )
            """,)


@dataclass(frozen=True)
class LocalGrant:
    """Trusted adapter configuration, not a permission claim from a request."""
    origin: LocalContext
    capabilities: frozenset[str]


@dataclass(frozen=True)
class Receipt:
    state: str
    reason: str | None = None
    mode: str | None = None
    replayed: bool = False


class OperationJournal:
    """A trusted, private SQLite database. Only one execution owns a reservation.

    A running entry surviving a crash is deliberately not replayed. A later
    supervisor can reconcile it, but must never equate a claim with completion.
    This is not a transaction protocol for an external side effect.
    """

    def __init__(self, path):
        self._path = path
        with closing(self._connect()) as db, db:
            db.execute(OPERATION_SCHEMA[0])

    def _connect(self):
        db = sqlite3.connect(self._path, timeout=5)
        try:
            db.execute("PRAGMA synchronous=FULL")
        except Exception:
            db.close()
            raise
        return db

    def reserve(self, operation_id, fingerprint):
        with closing(self._connect()) as db, db:
            cursor = db.execute(
                "INSERT INTO operations (id,fingerprint,state) VALUES (?,?,'running') "
                "ON CONFLICT(id) DO NOTHING", (operation_id, fingerprint))
            if cursor.rowcount == 1:
                return None
            previous, state, detail = db.execute(
                "SELECT fingerprint,state,detail FROM operations WHERE id=?",
                (operation_id,)).fetchone()
        if previous != fingerprint:
            return Receipt("denied", "operation_id_conflict")
        if state == "running":
            return Receipt("unconfirmed", "prior_execution_not_confirmed", replayed=True)
        if state == "completed" and detail in _MODES:
            return Receipt("completed", mode=detail, replayed=True)
        if state == "failed" and detail in {"handler_failed", "invalid_status"}:
            return Receipt("failed", reason=detail, replayed=True)
        return Receipt("unconfirmed", "invalid_journal_state", replayed=True)

    def finish(self, operation_id, fingerprint, result):
        with closing(self._connect()) as db, db:
            cursor = db.execute("UPDATE operations SET state=?,detail=? "
                                "WHERE id=? AND fingerprint=? AND state='running'",
                                (result.state, result.reason or result.mode,
                                 operation_id, fingerprint))
            if cursor.rowcount != 1:
                raise sqlite3.DatabaseError("reservation lost")


def execute_status(request, *, grant, registry, journal, read_status):
    """Run only the built-in neutral status handler, after independent checks."""
    if type(request) is not AcceptedRequest or type(grant) is not LocalGrant:
        return Receipt("denied", "invalid_execution_context")
    if type(grant.origin) is not LocalContext or request.origin != grant.origin:
        return Receipt("denied", "origin_mismatch")
    if request.operation != _OP or request.target != "local" or _OP not in grant.capabilities:
        return Receipt("denied", "scope_denied")
    try:
        revalidated = dispatch({"operation_id": request.operation_id,
                                "operation": request.operation, "target": request.target},
                               origin=grant.origin, registry=registry)
    except DispatchError as exc:
        return Receipt("denied", str(exc))
    if revalidated != request or request.provider != _PROVIDER:
        return Receipt("denied", "binding_changed")
    fingerprint = hashlib.sha256(json.dumps(
        ["local-status-v1", request.origin.device, request.origin.task,
         request.operation, request.target, request.provider], separators=(",", ":")
    ).encode()).hexdigest()
    try:
        previous = journal.reserve(request.operation_id, fingerprint)
    except sqlite3.Error:
        return Receipt("denied", "journal_unavailable")
    if previous is not None:
        return previous
    try:
        mode = read_status()
    except Exception:
        result = Receipt("failed", "handler_failed")
    else:
        result = (Receipt("completed", mode=mode) if type(mode) is str and mode in _MODES
                  else Receipt("failed", "invalid_status"))
    try:
        journal.finish(request.operation_id, fingerprint, result)
    except sqlite3.Error:
        return Receipt("unconfirmed", "completion_not_durable")
    return result
