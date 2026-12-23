"""Verify an ADAPT read in a disposable simulation, never on a real device."""
import argparse
import hashlib
import json

from adapt_inventory import ChannelHint, ExistingReadGrant, classify
from adapt_simulator import FrameDescription, Offer, learn_frame_order, study_unknown
from capability_registry import Need, Provider, Registry
from corectl import BASE, startup
from self_model import describe

_OFFER = Offer(ChannelHint("sim.future", "vision", True), "fixture.future", 7)
_DESCRIPTION = FrameDescription("fixture.future", 7, b"NEXT", "BGR")
# Independent expected RGB and literal simulated BGR wire payload.
_EXPECTED = hashlib.sha256(bytes.fromhex("000000 ff0000 00ff00 0000ff")).hexdigest()
_SAMPLE = b"NEXT" + bytes.fromhex("000000 0000ff 00ff00 ff0000")
_MAX_AGE = 5


class FixtureSelfCheck:
    """Hold only transient evidence for this one synthetic read capability."""

    def __init__(self, *, offer=_OFFER, description=_DESCRIPTION, expected=_EXPECTED,
                 calibration=None, cached_order=None):
        self._offer = offer
        self._description = description
        self._expected = expected
        self._calibration = calibration
        self._cached_order = cached_order
        self._origin = None
        self._learned = None
        self._verified_at = None
        self._last_tick = -1

    def _clock(self, now):
        if type(now) is not int or now < 0 or now < self._last_tick:
            raise ValueError("fixture clock must not go backwards")
        self._last_tick = now

    def verify(self, sample, grants, *, now):
        self._clock(now)
        # A failed fresh check supersedes an earlier good result.
        self._verified_at = None
        description = self._description
        self._learned = None
        self._origin = None
        if self._calibration is not None:
            prefix, reference = self._calibration
            if self._cached_order is not None:
                cached = FrameDescription(self._offer.protocol, self._offer.version, prefix, self._cached_order)
                previous = study_unknown(self._offer, cached, sample, self._expected, grants, now=now)
                if previous["decision"] == "candidate_validated_in_fixture":
                    self._learned, self._verified_at, self._origin = cached, now, "revalidated"
                    return previous["decision"]
            description, decision = learn_frame_order(self._offer, prefix, sample, reference, grants, now=now)
            if description is None:
                return decision
        result = study_unknown(self._offer, description, sample, self._expected, grants, now=now)
        if result["decision"] == "candidate_validated_in_fixture":
            self._verified_at = now
            if self._calibration is not None:
                self._learned = description
                self._origin = "learned"
                self._cached_order = description.channel_order
        return result["decision"]

    def report(self, grants, *, now):
        self._clock(now)
        channels = classify((self._offer.channel,), grants, now=now)
        allowed = channels[0]["existing_read"]
        at = self._verified_at
        if at is not None and (not allowed or now - at >= _MAX_AGE):
            self._verified_at = at = None
            self._learned = None
        registry = Registry((Provider("builtin", Need(BASE), probe_ok=True),))
        model = describe(startup(registry, required=(BASE, "vision.observe")),
                         {"launcher_channels": channels})
        model["scope"] = "disposable_fixture_process"
        # Deliberately separate synthetic evidence from operation_verified.
        model["fixture_check"] = {
            "capability": "vision.observe",
            "channel": self._offer.channel.name,
            "scope": "synthetic_only",
            "verified": at is not None,
            "verified_at_tick": at,
            "transport_opened": False,
        }
        if self._calibration is not None:
            model["fixture_check"]["learned_order"] = self._learned.channel_order if self._learned else None
            model["fixture_check"]["adapter_origin"] = self._origin if self._learned else None
        return model


# Second camera shares the unfamiliar protocol and framing, but not its pixels.
_ALT_OFFER = Offer(ChannelHint("sim.second", "vision", True), _OFFER.protocol, _OFFER.version)
_ALT_EXPECTED = hashlib.sha256(bytes.fromhex("ffffff ffff00 ff00ff 00ffff")).hexdigest()
_ALT_SAMPLE = b"NEXT" + bytes.fromhex("ffffff 00ffff ff00ff ffff00")


def two_camera_demo():
    a = FixtureSelfCheck()
    b = FixtureSelfCheck(offer=_ALT_OFFER, expected=_ALT_EXPECTED)
    a_only = (ExistingReadGrant(_OFFER.channel.name, 20),)
    both = (*a_only, ExistingReadGrant(_ALT_OFFER.channel.name, 20))

    def reports(grants, now):
        return {r["channel"]: r["verified"] for r in (
            card.report(grants, now=now)["fixture_check"] for card in (a, b)
        )}

    a.verify(_SAMPLE, a_only, now=10)
    read_b_with_a_grant = b.verify(_ALT_SAMPLE, a_only, now=10)
    after_a = reports(both, 10)
    frame_a_at_b = b.verify(_SAMPLE, both, now=11)
    after_wrong = reports(both, 11)
    b.verify(_ALT_SAMPLE, both, now=11)
    after_b = reports(both, 11)
    after_revoke_b = reports(a_only, 12)
    return {
        "scope": "synthetic_only",
        "read_b_with_a_grant": read_b_with_a_grant,
        "frame_a_at_b": frame_a_at_b,
        "after_a": after_a,
        "after_wrong": after_wrong,
        "after_b": after_b,
        "after_revoke_b": after_revoke_b,
        "after_grant_restored": reports(both, 13),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--two-cameras", action="store_true", help="compare two synthetic read channels")
    mode.add_argument("--before-read", action="store_true",
                        help="report from a fresh process without verifying a frame")
    args = parser.parse_args()
    if args.two_cameras:
        print(json.dumps(two_camera_demo(), indent=2))
        return 0
    check = FixtureSelfCheck()
    grants = (ExistingReadGrant(_OFFER.channel.name, 20),)
    result = {"before": check.report(grants, now=10)}
    if not args.before_read:
        result["decision"] = check.verify(_SAMPLE, grants, now=10)
        result["after"] = check.report(grants, now=10)
        result["expired"] = check.report(grants, now=15)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
