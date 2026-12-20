# SPDX-License-Identifier: GPL-3.0-or-later
"""Test ACT FBX scene-settings migration without importing bpy."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest

path = Path(__file__).resolve().parents[1] / "act_2025_2_1/common/config_json.py"
tree = ast.parse(path.read_text(encoding="utf-8"))
fn = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
          and node.name == "copy_fbx_defaults")
ns = {}
exec(compile(ast.Module(body=[fn], type_ignores=[]), str(path), "exec"), ns)
copy_fbx_defaults = ns["copy_fbx_defaults"]


class SceneProps(SimpleNamespace):
    def is_property_set(self, key):
        return key in vars(self)


class FBXDefaultsTests(unittest.TestCase):
    def setUp(self):
        self.prefs = SimpleNamespace(fbx_backend="ACT", fbx_clean_transforms=True, export_combine_instances=True)

    def test_migration_preserves_old_preferences(self):
        props = SceneProps(initialized=True)
        copy_fbx_defaults(props, self.prefs)
        self.assertEqual(props.fbx_backend, "ACT")
        self.assertTrue(props.fbx_clean_transforms)
        self.assertTrue(props.export_combine_instances)

    def test_saved_scene_values_are_retained(self):
        props = SceneProps(fbx_backend="BLENDER", fbx_clean_transforms=False, export_combine_instances=False)
        copy_fbx_defaults(props, self.prefs)
        self.assertEqual(props.fbx_backend, "BLENDER")
        self.assertFalse(props.fbx_clean_transforms)
        self.assertFalse(props.export_combine_instances)

    def test_partial_migration(self):
        props = SceneProps(fbx_backend="BLENDER")
        copy_fbx_defaults(props, self.prefs)
        self.assertEqual(props.fbx_backend, "BLENDER")
        self.assertTrue(props.fbx_clean_transforms)
        self.assertTrue(props.export_combine_instances)

    def test_copy_defaults_forces_update(self):
        props = SceneProps(fbx_backend="BLENDER", fbx_clean_transforms=False, export_combine_instances=False)
        copy_fbx_defaults(props, self.prefs, force=True)
        self.assertEqual(props.fbx_backend, "ACT")
        self.assertTrue(props.fbx_clean_transforms)
        self.assertTrue(props.export_combine_instances)


if __name__ == "__main__":
    unittest.main()
