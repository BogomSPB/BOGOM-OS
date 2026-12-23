"""In-process SOUL boundary for trusted local executors. No external transport."""
from copy import deepcopy
from dataclasses import dataclass
from enum import Enum
import sqlite3
from threading import RLock
import time
from typing import Optional

from embodiment import BodyDeclaration, describe_body_check, resolve_embodiment
from event_journal import JournalIntegrityError
from soul_foundation import FOUNDATION, FoundationContext
from temporal_memory import TemporalView


class Mode(str, Enum):
    NEUTRAL = "neutral"
    PERSONAL = "personal"
    SAFE_MODE = "safe_mode"


@dataclass(frozen=True)
class ResponseContext:
    """Profile metadata for this operation, never an authorization object."""
    mode: Mode
    name: Optional[str] = None
    purpose: Optional[str] = None
    communication: tuple[str, ...] = ()
    foundation: Optional[FoundationContext] = None


class CommitUnconfirmed(PermissionError):
    """The write may have committed; no personal receipt may be delivered."""


class SessionContext:
    """Each request opts into personal mode; no implicit upgrade or fallback."""

    def __init__(self, *, utc_now=None):
        self._utc_now = utc_now or (lambda: int(time.time()))
        self._time_view = TemporalView()
        self._mode = Mode.NEUTRAL
        self._runtime = None
        self._integrity_errors = (JournalIntegrityError,)
        self._generation = object()
        self._reply_generation = object()
        self._body = BodyDeclaration()
        self._check_generation = object()
        self._body_probes = {}
        self._lock = RLock()

    def _retire_body_check(self):
        self._body_probes.clear()
        self._check_generation = object()

    def _transition(self, mode):
        runtime = self._runtime
        self._runtime = None
        self._mode = mode
        self._generation = object()
        self._reply_generation = object()
        self._retire_body_check()
        if runtime is not None:
            runtime.close()

    def close(self):
        with self._lock:
            self._transition(Mode.SAFE_MODE if self._mode is Mode.SAFE_MODE else Mode.NEUTRAL)

    def open_from_trusted_launcher(self, factory):
        """Factory must perform genuine verification; never expose this to clients."""
        with self._lock:
            if self._mode is Mode.PERSONAL:
                raise PermissionError("Close the current SOUL session first")
            # A neutral boot must not require the optional personal runtime.
            # Resolve its error type before allowing any personal callback.
            try:
                from cryptography.exceptions import InvalidTag
            except ModuleNotFoundError as error:
                if error.name != "cryptography":
                    raise
                raise PermissionError("personal_runtime_unavailable") from None
            self._integrity_errors = (JournalIntegrityError, InvalidTag)
            runtime = None
            try:
                runtime = factory()
                runtime.identity_context()
            except PermissionError:
                if runtime is not None:
                    runtime.close()
                raise
            except (*self._integrity_errors, ValueError, OSError, sqlite3.Error):
                self._transition(Mode.SAFE_MODE)
                if runtime is not None:
                    runtime.close()
                raise
            except BaseException:
                if runtime is not None:
                    runtime.close()
                raise
            self._runtime = runtime
            self._mode = Mode.PERSONAL
            self._generation = object()
            self._reply_generation = object()
            self._retire_body_check()

    def attach_body_from_launcher(self, body):
        with self._lock:
            self._body = body
            self._reply_generation = object()
            self._retire_body_check()

    def begin_embodiment(self):
        with self._lock:
            return resolve_embodiment(self._checked_profile(), self._body), self._reply_generation

    def appearance_portrait(self, world):
        from appearance import portrait
        with self._lock:
            if self._mode is not Mode.PERSONAL:
                return None, None
            profile = self._checked_profile()
            try:
                material = () if world is None else self._runtime.appearance_material(world)
                result = portrait(profile, material)
            except (*self._integrity_errors, OSError, sqlite3.Error):
                self._transition(Mode.SAFE_MODE)
                raise
            self._checked_profile()
            return result, self._generation

    def begin_body_check(self, world):
        with self._lock:
            profile = self._checked_profile()
            memory = None if world is None else self._runtime.memory_permissions(world)
            report = describe_body_check(profile, self._body, self._body_probes, memory)
            report["memory_world"] = world
            self._checked_profile()
            return report, self._check_generation

    def record_body_probe(self, marker, capability, passed):
        with self._lock:
            self._checked_profile()
            if marker is not self._check_generation:
                raise PermissionError("Body check has changed")
            if (capability not in (self._body.capabilities or ()) + self._body.local_channels
                    or type(passed) is not bool):
                raise ValueError("invalid_body_probe")
            result = "verified" if passed else "failed"
            if self._body_probes.get(capability) != result:
                self._body_probes[capability] = result
                self._check_generation = object()

    def _checked_profile(self):
        if self._mode is not Mode.PERSONAL:
            raise PermissionError("No active personal SOUL session")
        try:
            return self._runtime.identity_context()
        except (*self._integrity_errors, ValueError):
            self._transition(Mode.SAFE_MODE)
            raise
        except PermissionError:
            self._transition(Mode.NEUTRAL)
            raise
        except (OSError, sqlite3.Error):
            self._transition(Mode.SAFE_MODE)
            raise

    def recheck_from_trusted_launcher(self):
        """Check an attached session without opening or reauthorizing it."""
        with self._lock:
            if self._mode is not Mode.PERSONAL:
                return False
            try:
                self._checked_profile()
            except (PermissionError, *self._integrity_errors, ValueError, OSError, sqlite3.Error):
                return False
            return True

    def _after_write(self):
        try:
            self._checked_profile()
        except (PermissionError, *self._integrity_errors, ValueError, OSError, sqlite3.Error):
            raise CommitUnconfirmed("personal_write_unconfirmed") from None

    def memory_marker_from_launcher(self):
        with self._lock:
            self._checked_profile()
            return self._generation

    def encounter_transaction(self, marker, world, operation, check, *, erase=False):
        """Смена тела или профиля закрывает привязанные каналы общения."""
        with self._lock:
            if marker is not self._reply_generation:
                raise PermissionError("encounter_session_changed")
            self._checked_profile()
            try:
                result = self._runtime.encounter_transaction(world, operation, self._utc_now(), check, erase=erase)
            except PermissionError:
                # Отказ одному каналу не должен закрывать соседние каналы.
                self.recheck_from_trusted_launcher()
                raise
            except (JournalIntegrityError, sqlite3.Error, OSError):
                self._transition(Mode.SAFE_MODE)
                raise
            if operation is not None:
                self._after_write()
            return result

    def memory_for_bound_client(self, marker, *, writing, world, object_id,
                                location=None, parents=(), location_change=False):
        """Run only within a matching active session. Never return the profile."""
        with self._lock:
            if marker is not self._generation:
                raise PermissionError("Personal session has changed")
            self._checked_profile()
            try:
                if writing:
                    item = self._runtime.remember(world=world, object_id=object_id,
                                                  location=location, parents=parents)
                    result = {"event_id": item.event_id}
                elif location_change:
                    pair = self._runtime.recall(world=world, object_id=object_id, location_change=True)
                    rows = self._time_view.describe(pair, now=self._utc_now())["reports"]
                    # Два последовательных места не являются конкурирующими версиями.
                    result = {"change": rows if all(r["freshness"] in ("recent", "last_known")
                                                   for r in rows) else []}
                else:
                    items = self._runtime.recall(world=world, object_id=object_id)
                    if len(items) > 32:
                        result = None
                    else:
                        result = self._time_view.describe(items, now=self._utc_now())
            except JournalIntegrityError:
                self._transition(Mode.SAFE_MODE)
                raise
            except PermissionError:
                # This can be a scope denial, not a lost SOUL. CORE
                # rechecks the current profile before retaining any clients.
                raise
            except (OSError, sqlite3.Error):
                self._transition(Mode.SAFE_MODE)
                raise
            (self._after_write if writing else self._checked_profile)()
            return result

    def record_observation_from_launcher(self, *, world, object_id, location, evidence, parents, tier="auto"):
        """Trusted adapter only. Background input never opens a SOUL."""
        with self._lock:
            self._checked_profile()
            try:
                result = self._runtime.remember(world=world, object_id=object_id,
                    location=location, evidence=evidence, parents=parents, tier=tier)
            except JournalIntegrityError:
                self._transition(Mode.SAFE_MODE)
                raise
            except PermissionError:
                raise
            except (OSError, sqlite3.Error):
                self._transition(Mode.SAFE_MODE)
                raise
            self._after_write()
            return result.event_id if result is not None else None

    def begin(self, *, personal=False):
        """Return a context and a session marker for a trusted local executor."""
        with self._lock:
            if not personal:
                return ResponseContext(Mode.NEUTRAL), None
            profile = self._checked_profile()
            return ResponseContext(
                Mode.PERSONAL,
                name=profile["display_name"],
                purpose=profile["purpose"],
                communication=tuple(profile["communication"]),
                foundation=FOUNDATION,
            ), self._reply_generation

    def begin_voice(self):
        """Return the authenticated voice preference and its personal-session marker."""
        with self._lock:
            voice = self._checked_profile().get("voice")
            return deepcopy(voice), self._reply_generation

    def deliver_for_bound_client(self, marker, response):
        with self._lock:
            if marker is not self._generation:
                raise PermissionError("Personal session has changed")
            self._checked_profile()
            return response

    def deliver(self, marker, response, *, personal=False):
        """Release a result only when the original personal session is still authorized."""
        with self._lock:
            if not personal:
                if marker is not None:
                    raise PermissionError("A personal result cannot be relabeled as neutral")
                return response
            if marker is not self._reply_generation and marker is not self._check_generation:
                raise PermissionError("Personal session or body has changed")
            self._checked_profile()
            return response

    def attached_for_local_panel(self):
        """A coordinator attachment indicator, not a proof of authentication."""
        with self._lock:
            return self._mode is Mode.PERSONAL and self._runtime is not None

    def current_mode(self):
        with self._lock:
            if self._mode is Mode.PERSONAL:
                try:
                    self._checked_profile()
                except (PermissionError, OSError, sqlite3.Error, *self._integrity_errors, ValueError):
                    pass
            return self._mode
