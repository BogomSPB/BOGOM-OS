"""Freshness affects use, never deletion or truth; trusted observation metadata."""
from dataclasses import dataclass
from types import MappingProxyType

FRESH_FOR_SECONDS = MappingProxyType({
    "portable_object": 10 * 60,
    "building": 90 * 24 * 60 * 60,
    "conversation_event": 30 * 24 * 60 * 60,
})
ALLOWED_SOURCES = frozenset({"observed", "map", "reported", "inferred"})
_MAX_UNIX = 253402300799  # 9999-12-31T23:59:59Z


def valid_unix(value):
    return type(value) is int and 0 <= value <= _MAX_UNIX


@dataclass(frozen=True)
class Evidence:
    observed_at: int  # UTC seconds; observation age, not time of import
    object_class: str
    source: str

    def __post_init__(self):
        if (not valid_unix(self.observed_at) or type(self.object_class) is not str
                or self.object_class not in FRESH_FOR_SECONDS or type(self.source) is not str
                or self.source not in ALLOWED_SOURCES):
            raise ValueError("Invalid temporal memory evidence")


class TemporalView:
    """Track local clock regressions within this running process only."""
    def __init__(self):
        self._last = None

    def describe(self, reports, *, now):
        healthy_clock = valid_unix(now) and (self._last is None or now >= self._last)
        if healthy_clock:
            self._last = now
        multiple = len({report.location for report in reports}) > 1
        items = []
        for report in reports:
            e = report.evidence
            result = {"event_id": report.event_id, "location": report.location}
            if e is None:
                result["freshness"] = "undated"
            else:
                result.update(observed_at=e.observed_at, source=e.source,
                              object_class=e.object_class)
                if not healthy_clock or e.observed_at > now:
                    result["freshness"] = "clock_unknown"
                elif now - e.observed_at >= FRESH_FOR_SECONDS[e.object_class]:
                    result["freshness"] = "last_known"
                else:
                    result["freshness"] = "recent"
            items.append(result)
        output = {"reports": items}
        if multiple:
            output["conflicting_locations"] = True
        return output
