"""Виртуальная опора с известным знаком реакции и меняющимся ускорением."""
import math
import unittest

from release_watch import ReleaseWatch


def packet(tick, force):
    acc = 4.0 if tick % 31 < 15 else -5.0
    reaction = force + .01 * acc
    return tuple((tick, x) for x in (force, reaction, acc, 0., -reaction / 3300., 0.))


class ReleaseWatchTest(unittest.TestCase):
    def make(self):
        self.session = object()
        return ReleaseWatch(self.session, (.01, .01), (-3300., -1.))

    def trace(self, force=None, transform=None, n=189):
        watch = self.make()
        events = []
        for tick in range(1, n + 1):
            value = force(tick) if force else (.38 if tick <= 40 else 0.)
            packets = packet(tick, value)
            if transform:
                packets = transform(tick, packets)
            event = watch.read(self.session, tick, packets)
            if event:
                events.append((event.kind, event.receiver_tick))
            self.assertLessEqual(len(watch._pending), 8)
            self.assertLess(len(watch._rows), 20)
        return events, watch

    @staticmethod
    def spike(indices, amount=.013):
        def apply(tick, row):
            if tick not in indices:
                return row
            return (row[0], (tick, row[1][1] + amount), *row[2:])
        return apply

    def test_nominal(self):
        events, watch = self.trace()
        self.assertEqual(events, [("start", 48), ("end", 88)])
        self.assertFalse(watch.pending_release)
        self.assertFalse(watch.lost)

    def test_direction_change_under_load(self):
        events, watch = self.trace(force=lambda t: .39)
        self.assertEqual(events, [("start", 48)])
        self.assertTrue(watch.pending_release)

    def test_contact_resumes_before_or_during_wait(self):
        for tick in range(41, 89):
            with self.subTest(tick=tick):
                events, watch = self.trace(force=lambda t: .38 if t <= 40 or t >= tick else 0.)
                self.assertEqual(events, [("start", 48)])
                self.assertTrue(watch.pending_release)
                self.assertEqual(watch.vetoes, int(tick > 80))

    def test_a_later_press_starts_a_new_observation(self):
        for tick in range(89, 109):
            with self.subTest(tick=tick):
                events, watch = self.trace(force=lambda t: .38 if t <= 40 or t >= tick else 0.)
                self.assertEqual(events[:2], [("start", 48), ("end", 88)])
                self.assertEqual(events[2][0], "start")
                self.assertTrue(watch.pending_release)

    def test_missing_channel_blocks_end_including_during_delivery(self):
        for channel in range(6):
            for tick in range(41, 89):
                def omit(t, row):
                    return row[:channel] + (None,) + row[channel + 1:] if t == tick else row
                with self.subTest(tick=tick, channel=channel):
                    events, watch = self.trace(transform=omit)
                    self.assertEqual(events, [("start", 48), ("lost", tick + 8)])
                    self.assertTrue(watch.lost)
                    self.assertFalse(watch.pending_release)

    def test_single_mechanical_outlier_resets_whole_window(self):
        for tick in range(41, 89):
            with self.subTest(tick=tick):
                events, watch = self.trace(transform=self.spike({tick}))
                expected = 108 if tick <= 60 else (128 if tick <= 80 else 148)
                self.assertEqual(events, [("start", 48), ("end", expected)])
                self.assertFalse(watch.lost)

    def test_multiple_or_excessive_outliers(self):
        for ticks, delta in [({41, 42}, .013), ({60, 61}, .013), ({41}, .04), ({18}, .013)]:
            events, watch = self.trace(transform=self.spike(ticks, delta))
            self.assertTrue(watch.lost)
            self.assertEqual(events[-1][0], "lost")
            self.assertNotIn("end", [e[0] for e in events])

    def test_residual_load_rejects_release(self):
        for residual in (.036, .0025):
            events, watch = self.trace(force=lambda t: .38 if t <= 40 else residual)
            self.assertEqual(events, [("start", 48)])
            self.assertTrue(watch.pending_release)

    def test_lower_limit_is_not_a_physical_gap(self):
        events, _ = self.trace(force=lambda t: .38 if t <= 40 else .0003)
        self.assertEqual(events, [("start", 48), ("end", 88)])

    def test_constant_latency_prevents_confirmation(self):
        def lag(t, row):
            sample = None if t <= 8 else packet(t-8, .38 if t-8 <= 40 else 0.)[2]
            return (*row[:2], sample, *row[3:])
        events, watch = self.trace(transform=lag)
        self.assertEqual(events, [("start", 48)])
        self.assertTrue(watch.pending_release)
        self.assertGreater(watch.vetoes, 0)

    def test_reordered_samples_by_source_time(self):
        def reorder(t, row):
            if t == 81:
                return (None, *row[1:])
            if t == 83:
                return ((81, 0.), *row[1:])
            if t == 84:
                return ((83, 0.), *row[1:])
            if t > 84:
                return ((t-1, 0.), *row[1:])
            return row
        events, watch = self.trace(transform=reorder)
        self.assertFalse(watch.lost)
        self.assertGreater(watch.vetoes, 0)
        self.assertEqual(events, [("start", 48)])

    def test_all_channels_stop(self):
        events, watch = self.trace(transform=lambda t, row: row if t <= 40 else (None,) * 6)
        self.assertEqual(events, [("start", 48), ("lost", 49)])
        self.assertTrue(watch.lost)

    def test_duplicate_and_invalid_values(self):
        for bad in ((1, 0.), (3, 0.), (True, 0.), (2, math.nan), (2, math.inf),
                    (2, True), (2, -1.), (2, 10**500), (2,), 0):
            watch = self.make()
            self.assertIsNone(watch.read(self.session, 1, packet(1, .2)))
            event = watch.read(self.session, 2, (bad, *packet(2, .2)[1:]))
            self.assertEqual(event.kind, "lost")
            self.assertIsNone(watch.read(self.session, 3, packet(3, .2)))

    def test_stale_session_and_receiver_clock(self):
        for bad in (object(), None):
            watch = self.make()
            self.assertEqual(watch.read(bad, 1, packet(1, .2)).reason, "session_changed")
        for bad in (True, 0, -1, 2, 1.0):
            watch = self.make()
            self.assertEqual(watch.read(self.session, bad, packet(1, .2)).reason, "receiver_clock")

    def test_configuration(self):
        for k, d in [((0., .01), (-1., -1.)), ((.01, .01), (-3300., 0.)),
                     ((.01, math.nan), (-3300., -1.)), ((), ()), ((.01, True), (-1., -1.))]:
            with self.assertRaises(ValueError):
                ReleaseWatch(object(), k, d)
        for token in (None, 1, "id"):
            with self.assertRaises(ValueError):
                ReleaseWatch(token, (.01, .01), (-3300., -1.))
