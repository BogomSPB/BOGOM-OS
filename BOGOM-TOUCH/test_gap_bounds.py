"""Граничные случаи оценки зазора без доступа к механике."""
import unittest

from gap_bounds import GapEstimate, estimate_gap


class GapBoundsTest(unittest.TestCase):
    def estimate(self, offset, **kwargs):
        settings = dict(threshold_um=100, error_um=10, layer_um=(0, 0))
        return estimate_gap(5, (5, offset + 70), (5, 70), **{**settings, **kwargs})

    def test_strict_lower_and_inclusive_upper(self):
        self.assertEqual(self.estimate(111), GapEstimate("above", 101, 121))
        self.assertEqual(self.estimate(110), GapEstimate("unknown", 100, 120))
        self.assertEqual(self.estimate(91), GapEstimate("unknown", 81, 101))
        self.assertEqual(self.estimate(90), GapEstimate("at_most", 80, 100))

    def test_unmeasured_layer_can_hide_contact(self):
        self.assertEqual(self.estimate(950, layer_um=(0, 960)), GapEstimate("unknown", -20, 960))
        self.assertEqual(self.estimate(950, layer_um=(900, 960)), GapEstimate("at_most", -20, 60))

    def test_thinner_layer_than_at_calibration(self):
        self.assertEqual(self.estimate(-20, layer_um=(-180, -150)), GapEstimate("above", 120, 170))

    def test_missing_limits_do_not_mean_zero(self):
        for bounds in ({}, dict(error_um=0), dict(layer_um=(0, 0))):
            result = estimate_gap(1, (1, 2000), (1, 0), threshold_um=100, **bounds)
            self.assertEqual(result, GapEstimate("unknown"))

    def test_invalid_or_delayed_sample(self):
        for packet in (None, (), (4, 0), (6, 0), (5.0, 0), (5, True), (5, float("nan")), [5, 0]):
            for a, b in ((packet, (5, 0)), ((5, 1000), packet)):
                self.assertEqual(estimate_gap(5, a, b, threshold_um=0, error_um=0, layer_um=(0, 0)),
                                 GapEstimate("unknown"))

    def test_matching_invalid_ticks(self):
        for tick in (0, -1, True, 1.0, None):
            self.assertEqual(estimate_gap(tick, (tick, 9), (tick, 1), threshold_um=1,
                                          error_um=0, layer_um=(0, 0)), GapEstimate("unknown"))

    def test_invalid_config(self):
        for k, values in (("error_um", (-1, False, 1.0)), ("threshold_um", (-1, True, None)),
                          ("layer_um", ((1, 0), (0,), (0, False), (0, 2.5), 1))):
            for v in values:
                with self.assertRaises(ValueError):
                    self.estimate(1, **{k: v})

    def test_interval_matches_enumeration(self):
        for delta in range(-3, 10):
            for lo, hi in ((-3, 0), (0, 2), (-2, 4), (0, 0)):
                for error in range(4):
                    gaps = [delta - d + e for d in range(lo, hi + 1)
                            for e in range(-error, error + 1)]
                    above = {gap > 3 for gap in gaps}
                    expected = {True: "above", False: "at_most"}[above.pop()] if len(above) == 1 else "unknown"
                    estimate = self.estimate(delta, layer_um=(lo, hi), threshold_um=3, error_um=error)
                    self.assertEqual(estimate, GapEstimate(expected, min(gaps), max(gaps)))
