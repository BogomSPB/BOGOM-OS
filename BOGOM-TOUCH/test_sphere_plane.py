"""Проверка геометрии и независимых эталонов без аппаратуры."""
from itertools import product
import unittest

from gap_bounds import GapEstimate, sphere_plane_gap


class SpherePlaneTest(unittest.TestCase):
    flat = (10101,) * 4
    unknown = GapEstimate("unknown")

    @staticmethod
    def channel(length, shift=0):
        return (7, length + shift), (7, 5000 + shift)

    def check_gap(self, rays=None, **changes):
        inputs = dict(tick=7, plane_tick=7, offset_um=12000, reference_um=5000,
                      axial=tuple(map(self.channel, self.flat if rays is None else rays)),
                      side=self.channel(2000), error_um=0, threshold_um=100)
        return sphere_plane_gap(**{**inputs, **changes})

    def test_horizontal_and_tilted(self):
        self.assertEqual(self.check_gap(), GapEstimate("above", 101, 101))
        # Наклон 3/4. Нормальное расстояние ровно 4/5 осевого.
        for rays in ((21625, 3625, 12625, 12625), (12625, 12625, 3625, 21625)):
            self.assertEqual(self.check_gap(rays), GapEstimate("at_most", 100, 100))
            self.assertEqual(self.check_gap(tuple(x + 1 for x in rays)),
                             GapEstimate("unknown", 100, 101))

    def test_independent_zero_shifts(self):
        rays = tuple(self.channel(10101, d) for d in (400, -400, 150, 90))
        self.assertEqual(self.check_gap(axial=rays, side=self.channel(2000, -370)),
                         self.check_gap())
        self.assertEqual(self.check_gap(error_um=1).relation, "unknown")

    def oblique(self, lengths=(13000,) * 4, **options):
        fixed = dict(offset_um=15600, drop_um=5500, side=self.channel(5600),
                     inward=tuple(self.channel(d, 90 * i) for i, d in enumerate(lengths)))
        return self.check_gap(**{"rays": (10500,) * 4, **fixed, **options})

    def test_inward_only_vetoes_an_existing_estimate(self):
        self.assertEqual(self.oblique(), GapEstimate("above", 500, 500))
        self.assertEqual(self.oblique(plane_tick=None), self.unknown)
        for i in range(4):
            lengths = [13000] * 4
            lengths[i] -= 910
            self.assertEqual(self.oblique(lengths), self.unknown)
            lengths[i] += 1820
            self.assertEqual(self.oblique(lengths), self.unknown)

    def test_inward_tilt_on_each_side(self):
        for i in range(4):
            rays, lengths = [10500] * 4, [13000] * 4
            rays[i], rays[i ^ 1] = 11800, 9200
            lengths[i], lengths[i ^ 1] = 13650, 12025
            self.assertEqual(self.oblique(lengths, rays=rays).relation, "above")
            lengths.reverse()
            self.assertEqual(self.oblique(lengths, rays=rays), self.unknown)

    def test_inward_includes_both_error_bounds(self):
        # При погрешности 5 мкм у обоих измерений разница до 18 мкм допустима.
        for sign in (-1, 1):
            self.assertEqual(self.oblique((13000 + sign * 18,) * 4, error_um=5).relation, "above")
            self.assertEqual(self.oblique((13000 + sign * 19,) * 4, error_um=5), self.unknown)

    def test_inward_missing_stale_or_occluded(self):
        for bad in (None, (), (self.channel(13000),) * 3, (((6, 13000), (7, 5000)),) * 4):
            self.assertEqual(self.oblique(inward=bad), self.unknown)
        for drop in (None, -1, True, 5500.0, 10500):
            self.assertEqual(self.oblique(drop_um=drop), self.unknown)
        # Длины сходятся с плоскостью, но луч мог пересечь сферу.
        self.assertEqual(self.oblique((16900,) * 4, drop_um=4000), self.unknown)
        # За пределами отрезка между измеренными точками нет интерполяции.
        self.assertEqual(self.oblique((39000,) * 4, rays=(20500,) * 4), self.unknown)

    def test_surface_and_limits_cannot_be_inferred(self):
        for tick in (None, 6, 8, 7.0, True):
            self.assertEqual(self.check_gap(plane_tick=tick), self.unknown)
        self.assertEqual(self.check_gap(error_um=None), self.unknown)
        self.assertEqual(self.check_gap((10000, 10000, 10500, 10500)), self.unknown)
        self.assertEqual(self.check_gap(self.flat[:3]), self.unknown)

    def test_stale_reference_or_missing_ray(self):
        channels = [self.channel(x) for x in (*self.flat, 2000)]
        for i, j in product(range(5), range(2)):
            for bad in (None, (6, 5000), (7, 0), (7, True), (7, -1), (7.0, 5000)):
                packets = channels.copy()
                pair = list(packets[i])
                pair[j] = bad
                packets[i] = tuple(pair)
                self.assertEqual(self.check_gap(axial=tuple(packets[:4]), side=packets[4]),
                                 self.unknown)

    def test_impossible_geometry(self):
        for value in (0, 12000, 12001):
            self.assertEqual(self.check_gap(side=self.channel(value)), self.unknown)
        for key in ("offset_um", "reference_um", "threshold_um", "error_um"):
            for value in (False, 1.0, -1):
                with self.assertRaises(ValueError):
                    self.check_gap(**{key: value})

    def test_bounds_cover_both_slopes_with_noise(self):
        # Независимая сверка по уравнению плоскости во всех углах диапазона ошибок.
        for dx, dy in ((0, 0), (3000, -9000), (-4500, 6000)):
            h = 12500
            actual = h / (1 + (dx / 12000)**2 + (dy / 12000)**2)**0.5 - 10000
            for a, b, c, d, e in product((-15, 0, 15), repeat=5):
                rays = (h + dx + a, h - dx + b, h + dy + c, h - dy + d)
                result = self.check_gap(rays, side=self.channel(2000 + e), error_um=15)
                self.assertLessEqual(result.lower_um, actual)
                self.assertGreaterEqual(result.upper_um, actual)
