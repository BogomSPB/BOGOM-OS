"""Read-only local service supervision. A heartbeat is a completed current tick."""
from dataclasses import dataclass
import sqlite3
from uuid import uuid4

from corectl import startup


@dataclass(frozen=True)
class Health:
    state: str
    reason: str | None
    boot_id: str
    uptime: int
    heartbeat_at: int | None
    state_saved_at: int | None
    is_paused: bool | None


class Supervisor:
    """One generation of a neutral supervisor, with injected monotonic clock.

    A previous generation's ticks are never imported. Persisted state may be
    older than this process; its independent wall-clock save time is advisory.
    Tick queries health only; it cannot start, finish, or replay a task.
    """
    def __init__(self, *, scheduler, clock, max_staleness=8, startup_grace=5, state_saved_at=None):
        self._clock = clock
        self._started = self._now()
        self._max_staleness = self._positive(max_staleness)
        self._startup_grace = self._positive(startup_grace)
        self._saved_at = None if state_saved_at is None else self._positive(state_saved_at)
        self._scheduler = scheduler
        self._boot_id = uuid4().hex
        self._heartbeat = None
        self._last_attempt = self._started
        self._paused = None
        self._outcome = ("starting", None)

    @staticmethod
    def _positive(value):
        if type(value) is not int or value <= 0:
            raise ValueError("invalid_clock_limit")
        return value

    def _now(self):
        value = self._clock()
        if type(value) is not int or value < 0:
            raise ValueError("invalid_clock_value")
        return value

    def tick(self, registry, *, required=("core.status",)):
        """Observe one complete tuple from Registry and Scheduler, or fail closed."""
        now = self._now()
        if now < self._last_attempt:
            self._outcome = ("degraded", "clock_regressed")
            self._paused = None
            self._heartbeat = None
            return self.health()
        self._last_attempt = now
        self._paused = None
        self._heartbeat = None
        try:
            report = startup(registry, required=tuple(sorted(set(required) | {"core.status"})))
            paused, has_reservation = self._scheduler.observe()
            if type(paused) is not bool or type(has_reservation) is not bool:
                raise ValueError("invalid_scheduler_report")
        except (sqlite3.Error, OSError, TypeError, ValueError, AttributeError, KeyError):
            self._outcome = ("degraded", "status_incomplete")
        else:
            # Freshness dates from completion, not the start of probes.
            finished = self._now()
            if finished < now:
                self._outcome = ("degraded", "clock_regressed")
                return self.health()
            if finished - now >= self._max_staleness:
                # После сна посреди проверки требуется новое наблюдение.
                self._last_attempt = finished
                self._outcome = ("degraded", "observation_stale")
                return self.health()
            self._heartbeat = self._last_attempt = finished
            self._paused = paused
            if report["mode"] != "ready":
                self._outcome = ("degraded", "required_capability_missing")
            elif has_reservation:
                self._outcome = ("needs_reconciliation", "reservation_unconfirmed")
            elif paused:
                self._outcome = ("paused", "owner_paused")
            else:
                self._outcome = ("ready", None)
        return self.health()

    def health(self):
        now = self._now()
        state, reason = self._outcome
        if now < self._last_attempt:
            state, reason = self._outcome = ("degraded", "clock_regressed")
            self._heartbeat = self._paused = None
        elif state == "starting" and now - self._started >= self._startup_grace:
            state, reason = "degraded", "first_tick_missing"
        elif self._heartbeat is not None and now - self._heartbeat >= self._max_staleness:
            state, reason = "degraded", "heartbeat_stale"
        return Health(state, reason, self._boot_id, max(now-self._started,0),
                      self._heartbeat, self._saved_at, self._paused)
