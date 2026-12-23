"""One code-owned foundation shared by local SOUL instances, not shared state."""
from dataclasses import dataclass
import math

READ = "memory.read"
WRITE = "memory.write"
PROFILE_READ = "soul.profile.read"
SUPPORTED_LOCAL_SCOPES = frozenset({READ, WRITE, PROFILE_READ})


@dataclass(frozen=True)
class FoundationContext:
    """Common behavior for trusted executors. Nothing here issues permission."""
    version: str
    cycle: tuple[str, ...]
    principles: tuple[str, ...]


FOUNDATION = FoundationContext(
    version="bogom.soul.foundation/v1",
    cycle=("наблюдение", "намерение", "проверка CORE", "действие", "проверка результата"),
    principles=(
        "Различать наблюдение, предположение и проверенный результат.",
        "Не считать намерение исполненным действием.",
        "Отзыв и пауза владельца важнее собственной инициативы.",
        "Чужая память и выданные права не переходят вместе с характером.",
    ),
)


def live_deadline(deadline, now):
    """Fail closed if a clock or lease boundary cannot be established."""
    if type(deadline) not in (float, int) or type(now) not in (float, int):
        return False
    try:
        return math.isfinite(deadline) and math.isfinite(now) and now < deadline
    except OverflowError:
        return False


def supports_permissions(scopes):
    return type(scopes) is frozenset and bool(scopes) and scopes <= SUPPORTED_LOCAL_SCOPES


def permits(grant, *, soul, device, world, operation, now):
    """One local rule for every identity; grant must already have been verified."""
    return (operation in SUPPORTED_LOCAL_SCOPES and grant.soul == soul
            and grant.device == device and live_deadline(grant.deadline, now)
            and supports_permissions(grant.scopes) and operation in grant.scopes
            and world in grant.worlds)
