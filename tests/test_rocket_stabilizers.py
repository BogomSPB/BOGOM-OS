# SPDX-License-Identifier: AGPL-3.0-only
from pathlib import Path
import json
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "BOGOM-INTELLIGENCE/gpu/text3d"))
try:
    from text3d import assemble, plan, remember, resolve
    from solids import build, mesh
finally:
    sys.path.pop(0)


def is_fin(part):
    # В этих примерах единственный прямой конус на корпусе — нос.
    return part[0] == "cone" and any(part[7:])


def body(parts, include_fins=False):
    # Сравнение относительно оси корпуса сохраняется после центрирования.
    origin = next(p[1:4] for p in parts if p[0] == "tube")
    return [
        (p[0], *(round(a - b, 5) for a, b in zip(p[1:4], origin)), *p[4:])
        for p in parts if include_fins or not is_fin(p)
    ]


def reaches(fin, tube):
    # В 24-угольник вписан эллипс с полуосями 95% соответствующих радиусов.
    x, y, z, w, h, d = tube[1:7]
    vertices, _ = build([fin])
    return any(abs(b-y) < h and ((a-x)/w)**2 + ((c-z)/d)**2 < .95**2
               for a, b, c in vertices)


class TestRocketStabilizers(unittest.TestCase):
    def test_explicit_fins_replace_default_pair_and_preserve_body(self):
        default = assemble("ракету")
        self.assertEqual(sum(map(is_fin, default)), 2)
        for word, count in (("двумя", 2), ("тремя", 3), ("четырьмя", 4),
                            ("шестью", 6), ("8", 8)):
            with self.subTest(word=word):
                parts = assemble(f"ракету с {word} стабилизаторами")
                self.assertEqual(sum(map(is_fin, parts)), count)
                self.assertCountEqual(body(parts), body(default))

    def test_synonym_uses_the_same_fin_count(self):
        self.assertEqual(assemble("ракету с четырьмя плавниками"),
                         assemble("ракету с четырьмя стабилизаторами"))

    def test_user_shape_takes_precedence_over_the_word_for_fin(self):
        with tempfile.TemporaryDirectory() as folder:
            remember(folder, "стабилизатором", plan("куб"))
            parts = assemble("ракету со стабилизатором", folder=folder)
            self.assertEqual(sum(map(is_fin, parts)), 2)
            self.assertEqual(sum(p[0] == "box" for p in parts), 4)

    def test_side_fins_reach_the_cylindrical_body(self):
        for variant in range(3):
            default = assemble("ракету", variant)
            for count in range(1, 25):
                with self.subTest(variant=variant, count=count):
                    parts = assemble(f"ракету с {count} стабилизаторами", variant)
                    self.assertCountEqual(body(parts), body(default))
                    self.assert_attached(parts, count)

    def assert_attached(self, parts, per_body):
        tubes = [p for p in parts if p[0] == "tube"]
        fins = [p for p in parts if is_fin(p)]
        self.assertTrue(tubes)
        self.assertEqual(len(fins), per_body * len(tubes))
        self.assertEqual(len(set(map(tuple, fins))), len(fins))
        for tube in tubes:
            self.assertEqual(sum(reaches(fin, tube) for fin in fins), per_body, tube)
        for fin in fins:
            self.assertEqual(sum(reaches(fin, tube) for tube in tubes), 1, fin)

    def test_multiple_rockets_each_get_a_complete_set(self):
        for n in (2, 3, 8):
            parts = assemble(f"{n} ракеты с четырьмя стабилизаторами")
            self.assertEqual(len(parts), n * 12)
            self.assert_attached(parts, 4)
        with self.assertRaisesRegex(ValueError, "Слишком много частей"):
            assemble("9 ракет с четырьмя стабилизаторами")

    def test_numbers_and_directions(self):
        for noun, count in (("плавником", 1), ("девятью плавниками", 9),
                            ("пятнадцатью стабилизаторами", 15),
                            ("двадцатью четырьмя стабилизаторами", 24)):
            self.assert_attached(assemble("ракету с " + noun), count)
        with self.assertRaisesRegex(ValueError, "до 24"):
            assemble("ракету с двадцатью пятью стабилизаторами")
        for direction, axis, sign in (("слева", 1, -1), ("справа", 1, 1),
                                      ("спереди", 3, 1), ("сзади", 3, -1)):
            with self.subTest(direction=direction):
                parts = assemble("ракету с тремя плавниками " + direction)
                self.assert_attached(parts, 3)
                tube = next(p for p in parts if p[0] == "tube")
                self.assertTrue(all(sign*(p[axis]-tube[axis]) > 0 for p in parts if is_fin(p)))
        self.assert_attached(assemble("ракету с двумя стабилизаторами слева и двумя справа"), 4)
        self.assert_attached(assemble("ракету с шестью плавниками вокруг"), 6)

    def test_add_to_a_saved_rocket_keeps_original_parts(self):
        with tempfile.TemporaryDirectory() as folder:
            for prompt, n in (("ракету", 2), ("ракету с тремя плавниками", 3)):
                original = plan(prompt)
                name = "форма " + str(n)
                remember(folder, name, original)
                current = resolve(folder, name, 0)
                for i in range(1, 4):
                    before = json.loads(current)["parts"]
                    current = resolve(folder, "два стабилизатора", 0, current)
                    after = json.loads(current)["parts"]
                    self.assertEqual(body(before, True), body(after[:len(before)], True))
                    self.assert_attached(after, n + 2*i)
                self.assertEqual(resolve(folder, name, 0), original)

    def test_mount_is_found_by_geometry_after_reordering(self):
        parts = list(reversed(assemble("две ракеты с четырьмя стабилизаторами", variant=2)))
        self.assert_attached(assemble("два плавника", base=parts), 6)
        with tempfile.TemporaryDirectory() as folder:
            remember(folder, "ракету", plan("цилиндр"))
            parts = assemble("ракету с четырьмя стабилизаторами", folder=folder)
            self.assertEqual(len(parts), 5)
            self.assertEqual(sum(p[0] == "tube" for p in parts), 1)

    def test_saved_names_do_not_replace_builtin_towers_or_wheels(self):
        with tempfile.TemporaryDirectory() as folder:
            for root, name in (("замок", "башенкой"), ("машину", "колесом")):
                remember(folder, name, plan("куб"))
                parts = assemble(f"{root} с {name}", folder=folder)
                self.assertEqual(parts[:-1], assemble(root))
                self.assertEqual(parts[-1][0], "box")

    def test_earlier_error_has_priority(self):
        with self.assertRaisesRegex(ValueError, "Слишком много частей"):
            assemble("ракету с 24 роботами и фываолдж")
        with self.assertRaisesRegex(ValueError, "Не знаю форму"):
            assemble("ракету с фываолдж и 25 стабилизаторами")

    def test_triangles_have_three_distinct_points_and_positive_area(self):
        for prompt in ("ракету", "ракету с четырьмя стабилизаторами",
                       "ракету с 24 плавниками вокруг"):
            points, faces = mesh(assemble(prompt))
            for number, face in enumerate(faces):
                message = f"{prompt}, грань {number}, вершины {face}"
                self.assertEqual(len(set(face)), 3, message)
                a, b, c = (points[i] for i in face)
                x, y, z = (j-i for i, j in zip(a, b))
                u, v, w = (j-i for i, j in zip(a, c))
                self.assertGreater((y*w-z*v)**2+(z*u-x*w)**2+(x*v-y*u)**2, 0, message)
