"""CORE v2: in-process memory access gate for an already verified local SOUL grant."""
from dataclasses import dataclass
import secrets
from threading import RLock

from boot_clock import elapsed_seconds
from event_journal import JournalIntegrityError
from soul_foundation import PROFILE_READ, READ, WRITE, live_deadline, permits, supports_permissions


@dataclass(frozen=True)
class VerifiedGrant:
    """Value produced by a trusted launcher, never decoded from a client request."""
    soul: str
    device: str
    worlds: frozenset[str]
    scopes: frozenset[str]
    deadline: float  # В шкале elapsed_seconds или переданных тестовых часов.


class MemoryAccess:
    def __init__(self, journals, *, device, clock=elapsed_seconds):
        self._journals = dict(journals)
        if any(soul != journal.soul for soul, journal in self._journals.items()):
            raise ValueError("A journal is registered under the wrong SOUL")
        self._device = device
        self._clock = clock
        self._sessions = {}
        self._blocked_souls = set()
        self._lock = RLock()

    def activate_verified(self, grant: VerifiedGrant) -> str:
        """Trusted launcher entry only. No FIDO2 checks are implemented here."""
        if (grant.soul not in self._journals or grant.device != self._device
                or not live_deadline(grant.deadline, self._clock())
                or not grant.worlds or not supports_permissions(grant.scopes)):
            raise PermissionError("SOUL grant is not valid for this CORE")
        token = secrets.token_urlsafe(32)
        with self._lock:
            if grant.soul in self._blocked_souls:
                raise PermissionError("SOUL memory is blocked pending trusted recovery")
            self._sessions[token] = VerifiedGrant(grant.soul, grant.device, frozenset(grant.worlds),
                                                  frozenset(grant.scopes), grant.deadline)
        return token

    def close(self, token: str) -> None:
        with self._lock:
            self._sessions.pop(token, None)

    def close_all(self) -> None:
        """A supervisor may close sessions on loss of trust or shutdown."""
        with self._lock:
            self._sessions.clear()

    def _require(self, token, soul, world, operation):
        grant = self._sessions.get(token)
        now = self._clock()
        if grant is not None and not live_deadline(grant.deadline, now):
            self._sessions.pop(token, None)
            grant = None
        if grant is None or not permits(grant, soul=soul, device=self._device, world=world,
                                        operation=operation, now=now):
            raise PermissionError("SOUL session does not allow this memory operation")
        return grant

    def _guard_integrity(self, soul, operation, *args, **kwargs):
        try:
            return operation(*args, **kwargs)
        except JournalIntegrityError:
            self._blocked_souls.add(soul)
            for token in tuple(self._sessions):
                if self._sessions[token].soul == soul:
                    self._sessions.pop(token)
            raise

    def _finish_read(self, token, soul, world):
        grant = self._require(token, soul, world, READ)
        if WRITE in grant.scopes and self._journals[soul].expiry_pending(world):
            # Записываем отметки об истечении до выдачи ответа, только
            # если сеанс по-прежнему разрешает запись в этот мир.
            self.purge_expired(token, soul=soul, world=world)
            self._require(token, soul, world, READ)

    def recall(self, token: str, *, soul: str, world: str, object_id: str, location_change=False):
        with self._lock:
            self._require(token, soul, world, READ)
            journal = self._journals[soul]
            read = journal.location_change if location_change else journal.recall
            reports = self._guard_integrity(soul, read, world, object_id)
            self._finish_read(token, soul, world)
            return reports

    def purge_expired(self, token, *, soul, world):
        with self._lock:
            self._require(token, soul, world, WRITE)
            return self._guard_integrity(soul, self._journals[soul].purge_expired, world)

    def appearance_material(self, token, *, soul, world):
        with self._lock:
            self._require(token, soul, world, READ)
            result = self._guard_integrity(soul, self._journals[soul].appearance_material, world)
            self._finish_read(token, soul, world)
            return result

    def remember(self, token: str, *, soul: str, world: str, object_id: str,
                 location: str, parents: tuple[str, ...] = (), evidence=None, tier="auto"):
        with self._lock:
            grant = self._require(token, soul, world, WRITE)
            # Do not silently join parallel histories: the caller must cite what it is updating.
            return self._guard_integrity(soul, self._journals[soul].append_local,
                device=grant.device, world=world, object_id=object_id,
                location=location, parents=parents, evidence=evidence, tier=tier,
            )
