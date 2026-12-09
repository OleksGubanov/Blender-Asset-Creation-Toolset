# SPDX-License-Identifier: GPL-3.0-or-later
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

PATH = Path(__file__).resolve().parents[1] / "act_2025_2_1/common/export_reset.py"
spec = importlib.util.spec_from_file_location("export_reset", PATH)
reset = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reset)


class Object:
    def __init__(self, name, parent=None, rotation_mode="XYZ", data=None):
        self.name = name
        self.parent = parent
        self.rotation_mode = rotation_mode
        self.data = data
        self.library = self.override_library = self.animation_data = None
        self.constraints = []
        self.location = (3, 4, 5)
        self.delta_location = (1, 2, 3)
        self.rotation_euler = (0.3, 0.4, 0.5)
        self.rotation_quaternion = (0.5, 0.5, 0.5, 0.5)
        self.rotation_axis_angle = (1, 0, 0, 1)
        self.delta_rotation_euler = (0.1, 0.2, 0.3)
        self.delta_rotation_quaternion = (0.5, 0.5, 0.5, 0.5)
        self.scale = (2, 3, 4)
        self.delta_scale = (2, 2, 2)


class ResetTests(unittest.TestCase):
    def setUp(self):
        self.context = NS(view_layer=NS(update=Mock()))
        self.settings = NS(export_mode="ALL", export_combine_meshes=False,
                           reset_rot=True, reset_scale=True, reset_loc=True,
                           apply_rot=True, apply_scale=True)

    def test_modes_and_combine(self):
        for mode in ("ALL", "PARENT", "INDIVIDUAL", "COLLECTION"):
            self.settings.export_mode = mode
            for combine in (True, False):
                self.settings.export_combine_meshes = combine
                self.assertEqual(reset.flags(self.settings),
                                 (mode in {"ALL", "PARENT"} and not combine,) * 3)

    def test_independent_objects_and_shared_data(self):
        mesh = object()
        objects = [Object(str(i), rotation_mode=mode, data=mesh)
                   for i, mode in enumerate(("XYZ", "QUATERNION", "AXIS_ANGLE"))]
        reset.reset_roots(self.context, objects, "ALL", (True, True, True))
        for obj in objects:
            self.assertIs(obj.data, mesh)
            self.assertEqual(obj.location, (0, 0, 0))
            self.assertEqual(obj.delta_location, (0, 0, 0))
            self.assertEqual(obj.scale, (1, 1, 1))
            self.assertEqual(obj.delta_scale, (1, 1, 1))
            self.assertEqual(obj.delta_rotation_euler, (0, 0, 0))
            self.assertEqual(obj.delta_rotation_quaternion, (1, 0, 0, 0))
        self.assertEqual(objects[0].rotation_euler, (0, 0, 0))
        self.assertEqual(objects[1].rotation_quaternion, (1, 0, 0, 0))
        self.assertEqual(objects[2].rotation_axis_angle, (0, 0, 1, 0))
        self.context.view_layer.update.assert_called_once()

    def test_parent_preserves_child_channels(self):
        root = Object("Parent")
        child = Object("Child", parent=root)
        before = child.__dict__.copy()
        reset.reset_roots(self.context, [root, child], "PARENT", (True, True, True))
        self.assertEqual(child.__dict__, before)
        self.assertEqual(root.location, (0, 0, 0))
        self.assertEqual(reset.apply_flags(self.settings, root, (True, True, True)), (False, False))
        self.assertEqual(reset.apply_flags(self.settings, child, (True, True, True)), (True, True))

    def test_partial_flags(self):
        obj = Object("A")
        before = obj.__dict__.copy()
        reset.reset_roots(self.context, [obj], "ALL", (False, False, True))
        before.update(location=(0, 0, 0), delta_location=(0, 0, 0))
        self.assertEqual(obj.__dict__, before)
        self.assertEqual(reset.apply_flags(self.settings, obj, (False, True, False)), (True, False))

    def test_no_reset_is_noop(self):
        obj = Object("A")
        before = obj.__dict__.copy()
        reset.reset_roots(self.context, [obj], "COLLECTION", (False, False, False))
        self.assertEqual(obj.__dict__, before)
        self.context.view_layer.update.assert_not_called()

    def test_incomplete_selection_rejected_before_mutation(self):
        root = Object("A")
        child = Object("B", parent=Object("External"))
        before = root.__dict__.copy()
        with self.assertRaisesRegex(RuntimeError, "Select the parent"):
            reset.reset_roots(self.context, [root, child], "ALL", (True, True, True))
        self.assertEqual(root.__dict__, before)

    def test_constrained_or_animated_root_rejected(self):
        for animated in (False, True):
            root = Object("Root")
            if animated:
                root.animation_data = NS(action=True, drivers=[], nla_tracks=[])
            else:
                root.constraints = [NS(mute=False, influence=1)]
            with self.assertRaises(RuntimeError):
                reset.reset_roots(self.context, [root], "PARENT", (True, True, True))
            self.assertEqual(root.location, (3, 4, 5))


if __name__ == "__main__":
    unittest.main()
