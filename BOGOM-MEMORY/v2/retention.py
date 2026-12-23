"""Срок жизни содержания события отсчитывается от его записи."""
from dataclasses import dataclass
from types import MappingProxyType

from temporal_memory import valid_unix

DURATIONS = MappingProxyType({"short": 3600, "medium": 30 * 86400, "long": 365 * 86400,
                              "permanent": None})


@dataclass(frozen=True)
class Retention:
    tier: str
    stored_at: int

    def __post_init__(self):
        if type(self.tier) is not str or self.tier not in DURATIONS or not valid_unix(self.stored_at):
            raise ValueError("invalid_retention")

    def expired(self, now):
        duration = DURATIONS[self.tier]
        return duration is not None and now >= self.stored_at + duration


def automatic_tier(evidence):
    if evidence is not None:
        if evidence.source == "inferred":
            return "short"
        if evidence.object_class == "building":
            return "long"
        if evidence.source == "observed" and evidence.object_class == "portable_object":
            return "short"
    return "medium"
