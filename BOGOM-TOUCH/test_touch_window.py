"""Искусственные такты одного датчика, без устройств."""
import unittest

from touch_window import summarize_window


class ForceWindowTest(unittest.TestCase):
    def window(self, samples, **changes):
        config = dict(start_ns=0, period_ns=250_000, count=20, threshold_n=.0625)
        config.update(changes)
        return summarize_window(samples, **config)

    def test_short_contact_between_slow_samples(self):
        samples = ((i * 250_000, .5 if i == 7 else 0.) for i in range(1, 21))
        r = self.window(samples)
        self.assertEqual((r.start_ns, r.end_ns, r.count), (0, 5_000_000, 20))
        self.assertEqual((r.peak_n, r.mean_n), (.5, .025))
        self.assertAlmostEqual(r.impulse_n_s, .000125)
        self.assertEqual((r.above_count, r.fraction_at_threshold), (1, .05))

    def test_same_peak_different_duration(self):
        short, long = [self.window([(1, .0625), (2, last)], period_ns=1, count=2)
                       for last in (0., .0625)]
        self.assertEqual(short.peak_n, long.peak_n)
        self.assertEqual((short.above_count, long.above_count), (1, 2))
        self.assertEqual(2 * short.impulse_n_s, long.impulse_n_s)

    def test_boundary_sample_belongs_only_to_previous_window(self):
        start = 2 ** 60
        a = self.window([(start + 1, 1)], start_ns=start, period_ns=1, count=1)
        b = self.window([(start + 2, 0)], start_ns=a.end_ns, period_ns=1, count=1)
        self.assertEqual((a.peak_n, b.peak_n), (1., 0.))
        with self.assertRaisesRegex(ValueError, "sample_time"):
            self.window([(start + 1, 1)], start_ns=a.end_ns, period_ns=1, count=1)

    def test_gap_duplicate_reversed_extra_and_truncated(self):
        for ticks in ([], [1], [1, 1], [1, 3], [2, 1], [1, 2, 3], [True, 2], [1., 2]):
            with self.subTest(ticks=ticks), self.assertRaises(ValueError):
                self.window([(i, 0.) for i in ticks], count=2, period_ns=1)

    def test_invalid_measurement_does_not_count_as_zero(self):
        for bad in (None, True, -1., '1', float("nan"), float("inf"), 10 ** 500):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "invalid_force"):
                self.window([(250_000, bad)], count=1)

    def test_incomplete_packet_yields_no_summary(self):
        for samples in (None, [None], [(250_000,)], [(250_000, .3, .4)]):
            with self.subTest(samples=samples), self.assertRaises(ValueError):
                self.window(samples, count=1)

    def test_invalid_settings(self):
        for options in (dict(period_ns=False), dict(start_ns=-1), dict(count=0),
                        dict(count=True), dict(period_ns=0), dict(threshold_n=0)):
            with self.subTest(options=options), self.assertRaisesRegex(ValueError, "invalid_"):
                self.window([], **options)

    def test_impulse_overflow_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "window_overflow"):
            self.window([(2_000_000_000, 1e308)], count=1, period_ns=2_000_000_000)
