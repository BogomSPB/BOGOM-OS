"""One local CORE lifecycle, with separate client and trusted-launcher entry points."""
from dataclasses import asdict
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from threading import RLock
import time
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "BOGOM-MEMORY" / "v2"))

from capability_registry import Need, Provider, Registry
from boot_clock import default_worker_clock, system_boot_id
from client_boundary import ClientBinding, parse, valid_text
from embodiment import BodyDeclaration
from auto_adapt_boot import AutoAdaptBoot
from presence_budget import PresenceBudget
from event_journal import JournalIntegrityError
from memory_access import READ, WRITE
from dispatcher import DispatchError, LocalContext, dispatch
from local_execution import OPERATION_SCHEMA, LocalGrant, OperationJournal, Receipt, execute_status
from local_scheduler import QUEUE_SCHEMA, Scheduler
from local_fixture_worker import FixtureWorkQueue, WORKER_SCHEMA
from install_state import InstallationLease, inspect_store, open_store
from local_supervisor import Supervisor
from session_context import CommitUnconfirmed, Mode, SessionContext
from temporal_memory import Evidence

STATUS = "core.status"
_UNBOUND_OBSERVATION = object()


class LocalCore:
    """Compose the local registry, queue, journal and SOUL boundary.

    Directory and callbacks belong to a trusted local launcher. This object
    is not a socket server or capabilities sandbox. Cooperating launches use a local lease.
    """
    def __init__(self, state_dir, *, clock=None, registry=None, fixture_worker=False, utc_now=None, boot_id=None):
        if type(fixture_worker) is not bool:
            raise ValueError("invalid_fixture_mode")
        root = Path(state_dir)
        self._lock = RLock()
        self._open = False
        self._lease = InstallationLease(root)
        try:
            queue_file = root / "queue.sqlite3"
            operations_file = root / "operations.sqlite3"
            queue_schema = WORKER_SCHEMA if fixture_worker else QUEUE_SCHEMA
            inspect_store(queue_file, queue_schema)
            inspect_store(operations_file, OPERATION_SCHEMA)
            self._registry = (Registry([Provider("builtin", Need(STATUS), probe_ok=True)])
                              if registry is None else registry)

            def new_queue(path):
                if fixture_worker:
                    return FixtureWorkQueue(path, boot_id=boot_id or system_boot_id)
                return Scheduler(path, capacity=1)

            self._queue = open_store(queue_file, queue_schema, new_queue)
            self._fixture_worker = fixture_worker
            self._clock = clock or default_worker_clock
            self._journal = open_store(operations_file, OPERATION_SCHEMA, OperationJournal)
            self._supervisor = Supervisor(scheduler=self._queue, clock=self._clock)
            self._session = SessionContext(utc_now=utc_now)
            self._body_presence = None
            self._connector_search = None
            self._clients = {}
            self._appearance = None
            self._appearance_generation = None
            self._appearance_started = None
            self._presence_budget = PresenceBudget()
            self._open = True
        except BaseException:
            self._lease.close()
            raise

    def _require_open(self):
        if not self._open:
            raise RuntimeError("core_closed")

    def snapshot(self):
        """Fixed neutral diagnostics; no SOUL profile, state path or job details."""
        with self._lock:
            self._require_open()
            return self._supervisor.health()

    def panel_state_from_launcher(self):
        """Only coarse operator status; no profile access or execution."""
        with self._lock:
            self._require_open()
            queued = self._queue.panel_pending(now=self._clock())
            # Recheck freshness after the aggregate read. A pending
            # reconciliation is degraded, never a successful worker signal.
            health = self._supervisor.health()
            state = ("degraded" if health.state == "needs_reconciliation" else health.state)
            # This lifecycle has no background worker processes. Its optional
            # synchronous fixture action uses the same launcher lock.
            return (state, 0, queued,
                    state == "ready" and self._session.attached_for_local_panel())

    def tick_from_launcher(self):
        with self._lock:
            self._require_open()
            preceding = self._supervisor.health()
            current = self._supervisor.tick(self._registry)
            if preceding.state != "ready" or current.state != "ready":
                self._close_session()
            elif not self._session.recheck_from_trusted_launcher():
                self._clients.clear()
                self._end_connector_search()
            elif self._connector_search is not None:
                self._connector_search.start_when_ready()
            return current

    def _require_fixture_worker(self):
        self._require_open()
        if not self._fixture_worker:
            raise PermissionError("fixture_worker_not_enabled")

    def submit_fixture_from_launcher(self, job_id, *, deadline):
        with self._lock:
            self._require_fixture_worker()
            return self._queue.submit_fixture(job_id, deadline=deadline, clock=self._clock)

    def pause_fixture_from_launcher(self, paused):
        with self._lock:
            self._require_fixture_worker()
            self._queue.pause(paused)

    def cancel_fixture_from_launcher(self, job_id):
        with self._lock:
            self._require_fixture_worker()
            self._queue.cancel(job_id)

    def fixture_state_from_launcher(self, job_id):
        with self._lock:
            self._require_fixture_worker()
            return self._queue.state(job_id)

    def fixture_receipt_from_launcher(self, job_id):
        with self._lock:
            self._require_fixture_worker()
            return self._queue.receipt(job_id)

    def run_fixture_from_launcher(self):
        """An explicit separate work step. A health tick remains read-only."""
        with self._lock:
            self._require_fixture_worker()
            if self.snapshot().state != "ready":
                return None
            return self._queue.run_one(self._clock)

    def neutral_operation(self, request, *, origin):
        """Only local STATUS has an executor here. No transport is installed."""
        with self._lock:
            self._require_open()
            try:
                accepted = dispatch(request, origin=origin, registry=self._registry)
            except DispatchError as exc:
                return Receipt("denied", str(exc))
            return execute_status(accepted, grant=LocalGrant(origin, frozenset({STATUS})),
                                  registry=self._registry, journal=self._journal,
                                  read_status=lambda: "ready" if self.snapshot().state == "ready"
                                  else "safe_mode")

    def open_soul_from_launcher(self, factory):
        with self._lock:
            self._require_open()
            if self.snapshot().state != "ready":
                raise PermissionError("core_not_ready_for_personal_session")
            self._session.open_from_trusted_launcher(factory)
            self._appearance_started = time.monotonic()
            self._end_connector_search()
            self._clients.clear()

    def _end_connector_search(self):
        if self._connector_search is not None:
            self._connector_search.close()
            self._connector_search = None

    def _close_session(self):
        self._end_connector_search()
        self._clients.clear()
        self._appearance = self._appearance_generation = self._appearance_started = None
        self._session.close()

    def close_soul_from_launcher(self):
        with self._lock:
            self._require_open()
            self._close_session()

    def encounter_memory_from_launcher(self, *, world):
        """Только для местного модуля общения. Внешним клиентам не передаётся."""
        if not valid_text(world, 128) or world != world.strip():
            raise ValueError("invalid_encounter_world")
        with self._lock:
            self._require_personal_ready()
            _, marker = self._session.begin(personal=True)

            def check():
                self._require_personal_ready()
                self._session.deliver(marker, None, personal=True)

            def transaction(operation=None, *, erase=False):
                with self._lock:
                    self._require_personal_ready()
                    result = self._session.encounter_transaction(marker, world, operation, check, erase=erase)
                    check()
                    return result

            transaction()
            return transaction

    def bind_client_from_launcher(self, *, world, scopes):
        """Called only by the trusted local launcher, not exposed to clients."""
        with self._lock:
            self._require_open()
            if self.snapshot().state != "ready":
                self._close_session()
                raise PermissionError("core_not_ready_for_client")
            if (not valid_text(world, 128) or type(scopes) is not frozenset
                    or not 1 <= len(scopes) <= 2 or not scopes <= {READ, WRITE}):
                raise ValueError("invalid_client_policy")
            if len(self._clients) >= 16:
                raise PermissionError("local_client_limit")
            mark = self._session.memory_marker_from_launcher()
            connection = object()
            self._clients[connection] = ClientBinding(mark, world, scopes)
            return connection

    def revoke_client_from_launcher(self, connection):
        with self._lock:
            if type(connection) is object:
                self._clients.pop(connection, None)

    def client_memory(self, connection, request):
        """Accept only a server-held connection handle and a decoded request.

        Socket framing and peer authorization are deliberately not installed.
        Writes are not auto-retried; a lost receipt can mean a committed write.
        """
        return self._client_memory(connection, request, location_change=False)

    def client_location_change(self, connection, object_id):
        """Только локальный навык. Сетевой запрос не может выбирать режим истории."""
        return self._client_memory(connection, {"operation": READ, "object_id": object_id},
                                   location_change=True)

    def _client_memory(self, connection, request, *, location_change):
        with self._lock:
            if not self._open:
                return {"status": "denied"}
            if self.snapshot().state != "ready":
                self._close_session()
                return {"status": "denied"}
            binding = self._clients.get(connection) if type(connection) is object else None
            if binding is None:
                return {"status": "denied"}
            try:
                scope, object_id, location, parents = parse(request)
            except ValueError:
                return {"status": "invalid_request"}
            if scope not in binding.scopes:
                return {"status": "denied"}
            try:
                result = self._session.memory_for_bound_client(binding.mark, writing=scope == WRITE,
                    world=binding.world, object_id=object_id, location=location, parents=parents,
                    location_change=location_change)
            except CommitUnconfirmed:
                self._clients.clear()
                return {"status": "unconfirmed"}
            except JournalIntegrityError:
                self._clients.clear()
                return {"status": "denied"}
            except PermissionError:
                if self._session.current_mode() != Mode.PERSONAL:
                    self._clients.clear()
                return {"status": "denied"}
            except (OSError, sqlite3.Error):
                self._clients.clear()
                # The write may already be durable. Do not retry on this reply.
                return {"status": "unconfirmed" if scope == WRITE else "unavailable"}
            except ValueError:
                return {"status": "rejected"}
            return {"status": "result_too_large"} if result is None else {"status": "ok", **result}

    def record_observation_from_launcher(self, *, world, object_id, location, evidence, parents=(),
                                         tier="auto", expected_marker=_UNBOUND_OBSERVATION):
        """Only an already trusted adapter supplies observed time and source."""
        with self._lock:
            self._require_open()
            if self.snapshot().state != "ready":
                self._close_session()
                raise PermissionError("core_not_ready_for_observation")
            if type(evidence) is not Evidence:
                raise ValueError("invalid_observation_evidence")
            # Реплика из диалога относится к исходному подключению. Проверка
            # и запись выполняются под той же блокировкой, что и смена тела.
            if expected_marker is not _UNBOUND_OBSERVATION:
                self._require_personal_ready()
                _, current = self._session.begin(personal=True)
                if current is not expected_marker:
                    raise PermissionError("observation_context_changed")
            return self._session.record_observation_from_launcher(world=world, object_id=object_id,
                location=location, evidence=evidence, parents=parents, tier=tier)

    def prepare_personal_locally(self):
        with self._lock:
            self._require_personal_ready()
            return self._session.begin(personal=True)

    def _require_personal_ready(self):
        self._require_open()
        if self.snapshot().state != "ready":
            self._close_session()
            raise PermissionError("core_not_ready_for_personal_session")
        # A supplied presence channel can change between the heartbeat and delivery.
        check = self._body_presence
        if check is not None:
            try:
                present = check() is True
            except Exception:
                present = False
            if not present and self._body_presence is check:
                self.set_body_from_launcher(kind="unknown")

    def prepare_voice_locally(self):
        """Read an optional SOUL voice passport, bound to this live profile session."""
        with self._lock:
            if not self._open:
                raise PermissionError("core_not_ready_for_personal_session")
            self._require_personal_ready()
            return self._session.begin_voice()

    def render_plan_from_launcher(self, resources, scene):
        """Ресурсы текущего выхода сообщает доверенный местный адаптер."""
        with self._lock:
            self._require_open()
            return self._presence_budget.particles(resources if self.snapshot().state == "ready" else None, scene)

    def appearance_from_launcher(self, *, memory_world=None):
        """Выдать решение CORE о представлении. Способ просмотра на него не влияет."""
        from appearance import Appearance
        with self._lock:
            self._require_open()
            if self.snapshot().state != "ready":
                self._close_session()
            try:
                personal, generation = self._session.appearance_portrait(memory_world)
            except PermissionError:
                personal, generation = None, None
            if self._appearance is None or self._appearance_generation is not generation:
                self._appearance = Appearance(started=self._appearance_started)
                self._appearance_generation = generation
            return self._appearance.update(time.monotonic(), personal)

    def set_body_from_launcher(self, *, kind, declared_gender="unspecified", body_id=None,
                               capabilities=None, presence=None, local_channels=()):
        """A trusted connector reports a completed attachment, including re-entry."""
        body = BodyDeclaration(kind, declared_gender, body_id, capabilities, local_channels)
        if presence is not None and (not callable(presence) or kind == "unknown"):
            raise ValueError("invalid_body_presence")
        with self._lock:
            self._require_open()
            self._end_connector_search()
            self._body_presence = presence
            self._session.attach_body_from_launcher(body)

    def prepare_embodiment_locally(self):
        """Prepare a personal description bound to the current SOUL and body."""
        with self._lock:
            self._require_personal_ready()
            return self._session.begin_embodiment()

    def prepare_body_check_locally(self, *, world=None):
        """Compare a live SOUL, current connector declaration and actual local grant."""
        with self._lock:
            self._require_personal_ready()
            if world is not None and not valid_text(world, 128):
                raise ValueError("invalid_body_check_world")
            report, marker = self._session.begin_body_check(world)
            if all(row["declaration"] == "unknown" for row in report["capabilities"].values()):
                text = report["capabilities"]["text.dialog"]
                if "text.dialog" in report["local_channels"] and text["verification"] == "unchecked":
                    report["connector_search"] = {"inventory": "checking_text", "candidates": {}}
                else:
                    if self._connector_search is None:
                        self._connector_search = AutoAdaptBoot(search_connectors=True, monitor_changes=True)
                        self._connector_search.start_when_ready()
                    report["connector_search"] = self._connector_search.status()
            return report, marker

    def record_body_probe_from_launcher(self, marker, capability, *, passed):
        """Record a trusted launcher's independent operation check for this attachment."""
        with self._lock:
            self._require_personal_ready()
            self._session.record_body_probe(marker, capability, passed)

    def deliver_personal_locally(self, marker, result):
        with self._lock:
            self._require_personal_ready()
            return self._session.deliver(marker, result, personal=True)

    def deliver_client_memory_reply(self, connection, reply):
        """Release text to the same reader that the trusted skill used for lookup."""
        with self._lock:
            binding = self._clients.get(connection) if type(connection) is object else None
            if not self._open or binding is None or READ not in binding.scopes:
                raise PermissionError("memory_reader_no_longer_active")
            if self.snapshot().state != "ready":
                self._close_session()
                raise PermissionError("core_not_ready_for_personal_session")
            return self._session.deliver_for_bound_client(binding.mark, reply)

    def close(self):
        with self._lock:
            if self._open:
                try:
                    self._close_session()
                finally:
                    self._open = False
                    self._lease.close()

    def __enter__(self):
        self._require_open()
        return self

    def __exit__(self, *_):
        self.close()


def demo():
    """Start and reopen the same disposable installation. No hardware or network."""
    marker = str(uuid4())
    source = LocalContext("demo-local", "status")
    query = {"operation_id": marker, "operation": STATUS, "target": "local"}
    with TemporaryDirectory(prefix="bogom-local-core-") as root:
        with LocalCore(root) as first:
            before = first.snapshot()
            ready = first.tick_from_launcher()
            applied = first.neutral_operation(query, origin=source)
            assert before.state == "starting" and ready.state == "ready"
            assert applied.state == "completed" and not applied.replayed
        with LocalCore(root) as second:
            restarted = second.snapshot()
            now_ready = second.tick_from_launcher()
            replay = second.neutral_operation(query, origin=source)
            assert restarted.boot_id != ready.boot_id
            assert restarted.state == "starting" and now_ready.state == "ready"
            assert replay.replayed and replay.mode == "ready"
            return {"first_boot": before.state, "after_tick": ready.state,
                    "restarted": restarted.state, "new_boot": restarted.boot_id != ready.boot_id,
                    "durable_receipt": asdict(replay), "personal_profile": "not_opened"}


if __name__ == "__main__":
    import json
    print(json.dumps(demo()))
