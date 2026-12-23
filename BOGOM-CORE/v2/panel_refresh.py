"""Cadence for an already-running, trusted local launcher; no background work."""
import math

from boot_clock import elapsed_seconds
from panel_status import publish_from_launcher


class PanelRefresh:
    """Call from one launcher loop, after its normal health check.

    An export failure is visible to the caller but does not reschedule an
    immediate retry. Closing a launcher means ceasing calls; the reader's
    freshness deadline expires the last file. This is not a service.
    """

    def __init__(self, core, directory, *, monotonic_clock=elapsed_seconds):
        self._core = core
        self._directory = directory
        self._clock = monotonic_clock
        self._last_observed = None
        self._last_attempt = None

    def refresh_if_due(self):
        """Publish the first time and at most once per five elapsed seconds."""
        now = self._clock()
        if type(now) not in (int, float) or not math.isfinite(now):
            raise ValueError("panel_refresh_clock_unavailable")
        if self._last_observed is not None and now < self._last_observed:
            raise ValueError("panel_refresh_clock_reversed")
        self._last_observed = now
        if self._last_attempt is not None and now - self._last_attempt < 5:
            return None
        self._last_attempt = now
        return publish_from_launcher(self._core, self._directory)
