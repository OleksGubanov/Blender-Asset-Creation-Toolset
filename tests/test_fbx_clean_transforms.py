# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with python -m unittest discover -s tests -p test_fbx_clean_transforms.py."""
import importlib.util
from pathlib import Path
import struct
import unittest

path = Path(__file__).resolve().parents[1] / "act_2025_2_1/import_export/act_fbx/clean_transforms.py"
spec = importlib.util.spec_from_file_location("clean_transforms", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
clean = module.clean_local_trs


class CleanTransformsTests(unittest.TestCase):
    def test_reported_noise(self):
        loc, rot, scale = clean((0.0199994, -0.0000006, 2.9999998),
                                (-0.000007, 89.999998, 12.345678),
                                (0.9999998, -1.0000001, 1.234567), 100.0)
        self.assertEqual(loc, (0.02, 0.0, 3.0))
        self.assertEqual(rot, (0.0, 90.0, 12.345678))
        self.assertEqual(scale, (1.0, -1.0, 1.234567))

    def test_off_grid_preserved(self):
        loc = (0.153728, 0.02004, -0.02004)
        rot = (0.005, 45.005, -89.995)
        scale = (0.99995, -0.0000005, 0.0000005)
        self.assertEqual(clean(loc, rot, scale, 100.0), (loc, rot, scale))

    def test_large_float32_position(self):
        f32 = lambda v: struct.unpack("f", struct.pack("f", v))[0]
        result = clean((f32(150.1463), f32(99.7231), 0.0199994),
                       (0, 0, 0), (1, 1, 1), 100.0)
        self.assertEqual(result[0], (150.1463, 99.7231, 0.02))

    def test_centimeter_scene(self):
        result = clean((1.99994, -0.00006, 0.0), (0, 0, 0), (1, 1, 1), 1.0)
        self.assertEqual(result[0], (2.0, 0.0, 0.0))

    def test_no_zero_scale_collapse(self):
        result = clean((0, 0, 0), (0, 0, 0), (1e-8, -1e-8, 0.0), 100.0)
        self.assertEqual(result[2], (1e-8, -1e-8, 0.0))

    def test_clean_values_are_idempotent(self):
        values = ((0.02, 150.1463, -0.1), (0, 90, -180), (1, -1, 0.5))
        self.assertEqual(clean(*values, 100.0), values)

    def test_invalid_unit_scale(self):
        for factor in (0, -1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                clean((0, 0, 0), (0, 0, 0), (1, 1, 1), factor)


if __name__ == "__main__":
    unittest.main()
