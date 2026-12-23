"""Local v2 memory merge. Accepts only events already trusted by the caller."""
from collections import defaultdict, deque
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import sqlite3
from threading import Lock
import time
from uuid import uuid4
from weakref import WeakValueDictionary

from temporal_memory import Evidence
from retention import Retention, automatic_tier


@dataclass(frozen=True)
class Report:
    event_id: str
    soul: str
    device: str
    world: str
    object_id: str
    location: str
    parents: tuple[str, ...] = ()
    evidence: Evidence | None = None
    retention: Retention | None = None


@dataclass(frozen=True)
class Forgotten:
    event_id: str
    soul: str
    world: str
    object_id: str
    parents: tuple[str, ...]

    @classmethod
    def from_report(cls, report):
        return cls(report.event_id, report.soul, report.world, report.object_id, report.parents)


def _encode(report: Report | Forgotten) -> str:
    fields = (report.event_id, report.soul, report.world, report.object_id, *report.parents)
    if type(report) is Report:
        fields += (report.device, report.location)
    if any(not isinstance(value, str) or not value.strip() for value in fields):
        raise ValueError("Empty or invalid report field")
    if report.event_id in report.parents or len(set(report.parents)) != len(report.parents):
        raise ValueError("Invalid parent list")
    data = asdict(report)
    if type(report) is Forgotten:
        data["forgotten"] = True
    else:
        for key, expected in (("evidence", Evidence), ("retention", Retention)):
            value = getattr(report, key)
            if value is None:
                data.pop(key)
            elif type(value) is not expected:
                raise ValueError("Invalid memory " + key)
    data["parents"] = sorted(report.parents)
    return json.dumps(data, ensure_ascii=False, sort_keys=True)


def _decode(payload: str) -> Report | Forgotten:
    data = json.loads(payload)
    data["parents"] = tuple(data["parents"])
    if "forgotten" in data:
        if data.pop("forgotten") is not True:
            raise ValueError("Invalid expiration marker")
        return Forgotten(**data)
    if "evidence" in data:
        data["evidence"] = Evidence(**data["evidence"])
    if "retention" in data:
        data["retention"] = Retention(**data["retention"])
    return Report(**data)


def _resolved(events: dict[str, Report | Forgotten]) -> set[str]:
    """Accept causal order independent of arrival time. Missing ancestors stay pending."""
    children = defaultdict(list)
    known_deps = {}
    ready = set()
    for event_id, report in events.items():
        known_deps[event_id] = 0
        for parent_id in report.parents:
            parent = events.get(parent_id)
            if parent is None:
                continue
            if parent.soul != report.soul:
                raise ValueError("Parent belongs to another soul")
            children[parent_id].append(event_id)
            known_deps[event_id] += 1
    queue = deque(event_id for event_id, count in known_deps.items() if not count)
    processed = 0
    while queue:
        event_id = queue.popleft()
        processed += 1
        if all(parent in ready for parent in events[event_id].parents):
            ready.add(event_id)
        for child in children[event_id]:
            known_deps[child] -= 1
            if not known_deps[child]:
                queue.append(child)
    if processed != len(events):
        raise ValueError("Cycle in memory history")
    return ready


class JournalIntegrityError(ValueError):
    """The selected store does not match the expected format or integrity checks."""


class _ExpiryState:
    """Общие отметки открытых экземпляров одной базы в текущем процессе."""

    def __init__(self):
        self.readers = Lock()
        self.lock = Lock()
        self.hidden = {}


_expiry_states = WeakValueDictionary()
_expiry_states_lock = Lock()


class Journal:
    """Plaintext journal for test fixtures; use SealedJournal for encrypted storage."""

    def __init__(self, path: Path, soul: str):
        self.path, self.soul = path, soul
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._file_identity = self._identity()
            self._check_store(db)
            db.execute("CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        self._init_expiry()

    def _check_store(self, db: sqlite3.Connection) -> None:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'sealed_metadata'").fetchone():
            raise JournalIntegrityError("Encrypted journal requires an explicit key")

    def _store_payload(self, key: str, payload: str):
        return payload

    def _load_payload(self, key: str, payload) -> str:
        if not isinstance(payload, str):
            raise JournalIntegrityError("Unexpected plaintext journal record format")
        return payload

    def _events(self, db: sqlite3.Connection) -> dict[str, Report | Forgotten]:
        events = {}
        for key, payload in db.execute("SELECT id, payload FROM reports"):
            raw = self._load_payload(key, payload)
            try:
                report = _decode(raw)
                _encode(report)
            except (TypeError, ValueError, KeyError) as error:
                raise JournalIntegrityError("Invalid memory report") from error
            if report.event_id != key:
                raise JournalIntegrityError("Unexpected event ID")
            events[key] = report
        return events

    def _ingest(self, db: sqlite3.Connection, reports: tuple[Report, ...]) -> int:
        inserted = 0
        for report in reports:
            if type(report) is not Report or report.soul != self.soul:
                raise ValueError("Report belongs to another soul")
            payload = _encode(report)
            prior = db.execute("SELECT payload FROM reports WHERE id = ?", (report.event_id,)).fetchone()
            if prior is not None:
                raw = self._load_payload(report.event_id, prior[0])
                if raw != payload and raw != _encode(Forgotten.from_report(report)):
                    raise ValueError("Conflicting payload for an existing event ID")
                continue
            if report.retention and report.retention.expired(int(time.time())):
                payload = _encode(Forgotten.from_report(report))
            db.execute("INSERT INTO reports VALUES (?, ?)",
                       (report.event_id, self._store_payload(report.event_id, payload)))
            inserted += 1
        _resolved(self._events(db))
        return inserted

    def _identity(self):
        try:
            info = Path(self.path).stat()
        except OSError as exc:
            raise JournalIntegrityError("Невозможно проверить файл журнала") from exc
        return info.st_dev, info.st_ino

    def _check_file(self):
        if self._identity() != self._file_identity:
            raise JournalIntegrityError("Файл журнала заменён во время сеанса")

    @contextmanager
    def _transaction(self, *, write=False):
        # После открытия сеанса даже запись не должна создавать новую базу.
        self._check_file()
        url = Path(self.path).resolve().as_uri() + ("?mode=rw" if write else "?mode=ro")
        try:
            with closing(sqlite3.connect(url, uri=True)) as db, db:
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                self._check_file()
                self._check_store(db)
                yield db
                self._check_file()
        except sqlite3.Error:
            # Отличаем исчезновение файла при открытии от обычной занятости базы.
            self._check_file()
            raise
        self._check_file()

    def ingest_trusted(self, *reports: Report) -> int:
        """Atomically import test-fixture or externally authenticated events."""
        with self._transaction(write=True) as db:
            return self._ingest(db, reports)

    def verify_history(self):
        """Read and validate the full stored history in a single snapshot."""
        with self._transaction() as db:
            _resolved(self._events(db))

    def append_local(self, *, device: str, world: str, object_id: str, location: str,
                     parents: tuple[str, ...] = (), evidence: Evidence | None = None, tier="auto") -> Report | None:
        """Validate cited parents and append under the same write transaction."""
        if tier == "discard":
            return None
        if evidence is not None and type(evidence) is not Evidence:
            raise ValueError("Invalid memory evidence")
        now = int(time.time())
        retention = Retention(automatic_tier(evidence) if tier == "auto" else tier, now)
        report = Report(uuid4().hex, self.soul, device, world, object_id, location, tuple(parents), evidence, retention)
        with self._transaction(write=True) as db:
            events = self._events(db)
            self._expire(db, events, now, world)
            if parents:
                known = {item.event_id: item
                         for item in self._recall(events, world, object_id)}
                if not set(parents) <= known.keys():
                    raise ValueError("Local update must cite known current reports for the same object")
                for parent_id in parents:
                    prior = known[parent_id].evidence
                    if prior is not None and (evidence is None
                                              or evidence.observed_at < prior.observed_at):
                        raise ValueError("Older or undated observation cannot supersede newer evidence")
            self._ingest(db, (report,))
        return report

    def _init_expiry(self, store_id=None):
        # Подключаться только после проверки базы. Копии файла и другие
        # владельцы не должны получать отметки друг друга.
        self._check_file()
        key = (*self._file_identity, self.soul, store_id)
        with _expiry_states_lock:
            state = _expiry_states.get(key)
            if state is None:
                state = _expiry_states[key] = _ExpiryState()
            self._expiry = state

    def expiry_pending(self, world):
        with self._expiry.lock:
            return world in self._expiry.hidden

    def _expired(self, events, now, world, *, reading=False):
        with self._expiry.lock:
            hidden = self._expiry.hidden.get(world, ())
            expired = [r for r in events.values() if type(r) is Report and r.soul == self.soul
                       and r.world == world and r.retention
                       and (r.event_id in hidden or r.retention.expired(now))]
            if reading:
                # После подтверждённой очистки в следующем полном снимке
                # вместо Report уже будет Forgotten. Его номер больше не нужен.
                if expired:
                    self._expiry.hidden[world] = {r.event_id for r in expired}
                else:
                    self._expiry.hidden.pop(world, None)
            return expired

    def _expire(self, db, events, now, world):
        expired = self._expired(events, now, world)
        if expired:
            db.execute("PRAGMA secure_delete=ON")
        for report in expired:
            marker = Forgotten.from_report(report)
            payload = self._store_payload(marker.event_id, _encode(marker))
            db.execute("UPDATE reports SET payload=? WHERE id=?", (payload, marker.event_id))
            events[marker.event_id] = marker
        return len(expired)

    def purge_expired(self, world):
        with self._transaction(write=True) as db:
            events = self._events(db)
            _resolved(events)
            return self._expire(db, events, int(time.time()), world)

    def _live_events(self, world):
        # Старый снимок нельзя обрабатывать после нового, из которого уже
        # убраны временные номера. Писатель не ждёт эту блокировку.
        with self._expiry.readers:
            with self._transaction() as db:
                events = self._events(db)
            for report in self._expired(events, int(time.time()), world, reading=True):
                events[report.event_id] = Forgotten.from_report(report)
            self._check_file()
        return events

    def recall(self, world: str, object_id: str) -> tuple[Report, ...]:
        """Return all causally current reports; parallel reports are never silently overwritten."""
        return self._recall(self._live_events(world), world, object_id)

    def location_change(self, world: str, object_id: str) -> tuple[Report, ...]:
        """Последнее различие мест в одной непрерывной цепочке данного предмета."""
        events = self._live_events(world)
        relevant = {k for k, r in events.items() if r.soul == self.soul
                    and r.world == world and r.object_id == object_id}
        if not relevant <= _resolved(events):
            return ()
        current = self._heads(events, relevant)
        if len(current) != 1:
            return ()
        latest = row = current[0]
        while True:
            evidence = row.evidence
            if (not evidence or evidence.object_class != "portable_object"
                    or evidence.source not in ("observed", "reported")):
                return ()
            if row.location != latest.location:
                return row, latest
            # Повтор того же места или продление срока не означает перемещения.
            if len(row.parents) != 1 or row.parents[0] not in relevant:
                return ()
            prior = events[row.parents[0]]
            if (type(prior) is not Report or not prior.evidence
                    or prior.evidence.observed_at > evidence.observed_at):
                return ()
            row = prior

    def appearance_material(self, world):
        """Только действующие, непротиворечивые события беседы в разрешённом мире."""
        events = self._live_events(world)
        groups = defaultdict(set)
        for key in _resolved(events):
            r = events[key]
            if r.soul == self.soul and r.world == world and r.object_id.startswith("event."):
                groups[r.object_id].add(key)
        recent = []
        now = int(time.time())
        for group in groups.values():
            heads = self._heads(events, group)
            if len(heads) != 1:
                continue
            r = heads[0]
            if (r.evidence and r.evidence.object_class == "conversation_event"
                    and r.evidence.source in ("reported", "observed") and r.evidence.observed_at <= now):
                recent.append((r.evidence.observed_at, r.event_id, r.location[:512]))
        return tuple(row[2] for row in sorted(recent, reverse=True)[:32])

    def _recall(self, events, world, object_id):
        ready = _resolved(events)
        relevant = {key for key in ready if events[key].soul == self.soul
                    and events[key].world == world and events[key].object_id == object_id}
        return self._heads(events, relevant)

    @staticmethod
    def _heads(events, relevant):
        # Walk ancestors of the relevant reports, including through other objects.
        stack = [parent for key in relevant for parent in events[key].parents]
        superseded = set()
        while stack:
            key = stack.pop()
            if key not in superseded:
                superseded.add(key)
                stack.extend(events[key].parents)
        return tuple(events[key] for key in sorted(relevant - superseded) if type(events[key]) is Report)
