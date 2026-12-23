"""Учебные показания датчиков. Без подключения к оборудованию."""
import json
import unittest

from touch_stream import Body, TouchStream


class TouchStreamTest(unittest.TestCase):
    def setUp(self):
        self.body = Body("virtual", "arm", 1)
        self.sensor = TouchStream(self.body, "palm")

    def sample(self, seq, force):
        return self.sensor.read(self.body, seq, seq / 200., force)

    def test_onset_peak_release_and_next_contact(self):
        self.assertIsNone(self.sample(0, .35))
        start = self.sample(1, .15)
        self.assertTrue(self.sensor.active)
        self.assertEqual(start, dict(kind="start", site="palm", first_seq=0, seq=1,
                                     peak_n=.35, duration_s=.005, body_id="arm", session=1))
        for i, force in enumerate((.18, .85, .09, .06), 2):
            self.assertIsNone(self.sample(i, force))
        end = self.sample(6, .06)
        self.assertFalse(self.sensor.active)
        self.assertEqual(end["kind"], "end")
        self.assertAlmostEqual(end["duration_s"], .025)
        self.assertEqual((end["first_seq"], end["seq"], end["peak_n"]), (0, 6, .85))
        self.assertEqual(start["peak_n"], .35)
        self.assertIsNone(self.sample(7, .15))
        second = self.sample(8, .16)
        self.assertEqual((second["first_seq"], second["peak_n"]), (7, .16))

    def test_spike_dip_and_intermediate_values_do_not_create_contacts(self):
        values = [0., .9, .14, .2, .2, .05, .09, .12, .02, .03, .04]
        events = [self.sample(i, f) for i, f in enumerate(values)]
        valid = [ev for ev in events if ev]
        self.assertEqual([ev["kind"] for ev in valid], ["start", "end"])
        self.assertEqual([ev["seq"] for ev in valid], [4, 9])
        self.assertEqual(valid[1]["first_seq"], 3)
        self.assertEqual(valid[1]["peak_n"], .2)
        self.assertAlmostEqual(valid[1]["duration_s"], .025)

    def test_overlapping_sites_do_not_share_peak_or_state(self):
        other = TouchStream(self.body, "upper_arm", on_n=.3, off_n=.1)
        self.sample(1, .8)
        other.read(self.body, 1, .005, .35)
        palm = self.sample(2, .45)
        elbow = other.read(self.body, 2, .010, .4)
        self.assertEqual((palm["peak_n"], elbow["peak_n"]), (.8, .4))
        self.assertEqual((palm["site"], elbow["site"]), ("palm", "upper_arm"))
        self.assertEqual(self.sample(3, None)["kind"], "lost")
        self.assertTrue(other.active)
        self.assertIsNone(other.read(self.body, 3, .015, 0.))
        self.assertEqual(other.read(self.body, 4, .020, 0.)["kind"], "end")

    def test_loss_during_release_does_not_invent_release_or_duration(self):
        self.sample(1, 1.)
        self.sample(2, 1.1)
        self.sample(3, 0.)
        event = self.sample(4, None)
        self.assertEqual((event["kind"], event["peak_n"], event["first_seq"]), ("lost", 1.1, 1))
        self.assertAlmostEqual(event["duration_s"], .010)
        self.assertFalse(self.sensor.active)
        self.assertEqual(self.sensor.reason, "missing_feedback")
        self.assertIsNone(self.sample(5, 0.))
        self.assertIsNone(self.sample(6, 1.))
        self.assertIsNone(self.sample(7, 1.))
        self.assertEqual(self.sensor.reason, "missing_feedback")

    def test_loss_before_confirmation_keeps_contact_unknown(self):
        self.sample(1, 1.)
        event = self.sample(2, None)
        self.assertIsNone(event["first_seq"])
        self.assertEqual((event["kind"], event["peak_n"], event["duration_s"]), ("lost", 0., 0.))

    def test_new_instance_or_session_cannot_continue_old_contact(self):
        for session in (1, 2):
            stream = TouchStream(self.body, "elbow")
            other = Body("virtual", "arm", session)
            stream.read(self.body, 0, 0., 2.)
            stream.read(self.body, 1, .005, 3.)
            event = stream.read(other, 2, .010, 20.)
            self.assertEqual(event["kind"], "lost")
            self.assertEqual(event["reason"], "body_changed")
            self.assertEqual((event["session"], event["peak_n"]), (1, 3.))
            fresh = TouchStream(other, "elbow")
            self.assertIsNone(fresh.read(other, 2, .010, 20.))
            self.assertEqual(fresh.read(other, 3, .015, 20.)["session"], session)

    def test_bad_number_order_or_timing_latches_first_error(self):
        cases = [
            (True, .020, 1., "invalid_sequence"), (1., .020, 1., "invalid_sequence"),
            (-1, .020, 1., "invalid_sequence"), (3, .020, 1., "sequence_replay"),
            (5, .020, 1., "sequence_gap"), (4, .015, 1., "non_monotonic_time"),
            (4, .014, 1., "non_monotonic_time"), (4, .031, 1., "time_gap"),
            (4, float("nan"), 1., "invalid_time"), (4, False, 1., "invalid_time"),
            (4, .020, -1., "invalid_force"), (4, .020, float("nan"), "invalid_force"),
            (4, .020, float("inf"), "invalid_force"), (4, .020, True, "invalid_force"),
            (4, .020, "1", "invalid_force"), (4, .020, 10**400, "invalid_force"),
        ]
        for seq, seconds, force, reason in cases:
            with self.subTest(reason=reason):
                stream = TouchStream(self.body, "palm")
                stream.read(self.body, 3, .015, .35)
                event = stream.read(self.body, seq, seconds, force)
                self.assertEqual((event["kind"], event["reason"]), ("lost", reason))
                json.dumps(event, allow_nan=False)
                self.assertIsNone(stream.read(self.body, 4, .020, 3.))
                self.assertEqual(stream.reason, reason)

    def test_gap_boundary_and_flat_pressure_with_new_samples(self):
        for i in range(10):
            self.sensor.read(self.body, i, .015 * i, .15)
        self.assertTrue(self.sensor.active)
        self.assertIsNone(self.sensor.reason)

    def test_invalid_configuration(self):
        for kwargs in (dict(off_n=.15), dict(on_n=0.), dict(off_n=-.1),
                       dict(on_n=True), dict(max_gap_s=0.), dict(max_gap_s=float("inf"))):
            with self.assertRaises(ValueError):
                TouchStream(self.body, "palm", **kwargs)
        for site in ("", " ", " palm", "a\tb", "x"*129, None):
            with self.assertRaises(ValueError):
                TouchStream(self.body, site)
        with self.assertRaises(ValueError):
            TouchStream(None, "palm")

    def test_numpy_readings_and_serialization(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("Для проверки чисел NumPy нужен пакет NumPy")
        for i in range(2):
            event = self.sensor.read(self.body, np.int64(i), np.float64(i/200.), np.float64(.25))
        self.assertEqual(event["kind"], "start")
        self.assertEqual(json.loads(json.dumps(event, allow_nan=False)), event)


if __name__ == "__main__":
    unittest.main()
