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
    def __init__(self, name, parent=None, data=None):
        self.name = name
        self.parent = parent
        self.data = data
        self.library = self.override_library = self.animation_data = None
        self.constraints = []
        self.location = (3, 4, 5)
        self.delta_location = (1, 2, 3)
        self.rotation_euler = (0.3, 0.4, 0.5)
        self.scale = (2, 3, 4)


class ResetTests(unittest.TestCase):
    def setUp(self):
        self.context = NS(view_layer=NS(update=Mock()))

    def test_enabled_only_for_all_without_combine(self):
        for mode in ("ALL", "PARENT", "INDIVIDUAL", "COLLECTION"):
            for combine in (False, True):
                for checked in (False, True):
                    settings = NS(export_mode=mode, export_combine_meshes=combine, reset_loc=checked)
                    self.assertEqual(reset.enabled(settings), mode == "ALL" and not combine and checked)

    def test_shared_data_rotation_scale_and_restore(self):
        mesh = object()
        objects = [Object("A", data=mesh), Object("B", data=mesh)]
        objects[1].location = (6, 7, 8)
        before = [obj.__dict__.copy() for obj in objects]
        with reset.temporary_locations(self.context, objects, True):
            for obj in objects:
                self.assertEqual(obj.location, (0, 0, 0))
                self.assertEqual(obj.delta_location, (0, 0, 0))
                self.assertIs(obj.data, mesh)
                self.assertEqual(obj.rotation_euler, (0.3, 0.4, 0.5))
                self.assertEqual(obj.scale, (2, 3, 4))
        self.assertEqual([obj.__dict__ for obj in objects], before)
        self.assertEqual(self.context.view_layer.update.call_count, 2)

    def test_child_channels_unchanged(self):
        root = Object("Root")
        child = Object("Child", parent=root)
        before = child.__dict__.copy()
        with reset.temporary_locations(self.context, [root, child], True):
            self.assertEqual(root.location, (0, 0, 0))
            self.assertEqual(child.__dict__, before)
        self.assertEqual(child.__dict__, before)

    def test_restore_on_export_error(self):
        obj = Object("A")
        before = obj.__dict__.copy()
        with self.assertRaisesRegex(RuntimeError, "export failure"):
            with reset.temporary_locations(self.context, [obj], True):
                raise RuntimeError("export failure")
        self.assertEqual(obj.__dict__, before)

    def test_disabled_is_noop(self):
        obj = Object("A")
        before = obj.__dict__.copy()
        with reset.temporary_locations(self.context, [obj], False):
            self.assertEqual(obj.__dict__, before)
        self.context.view_layer.update.assert_not_called()

    def test_missing_parent_rejected_before_mutation(self):
        root = Object("A")
        child = Object("B", parent=Object("External"))
        before = root.__dict__.copy()
        with self.assertRaisesRegex(RuntimeError, "Select the parent"):
            with reset.temporary_locations(self.context, [root, child], True):
                self.fail("must not export")
        self.assertEqual(root.__dict__, before)

    def test_unsupported_roots_rejected(self):
        for kind in ("constraint", "animation", "library"):
            root = Object("Root")
            if kind == "constraint":
                root.constraints = [NS(mute=False, influence=1)]
            elif kind == "animation":
                root.animation_data = NS(action=True, drivers=[], nla_tracks=[])
            else:
                root.library = object()
            with self.assertRaises(RuntimeError):
                reset.roots_for_reset([root])
            self.assertEqual(root.location, (3, 4, 5))


if __name__ == "__main__":
    unittest.main()
