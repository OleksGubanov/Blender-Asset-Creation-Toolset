# SPDX-License-Identifier: GPL-3.0-or-later
"""Test pure routing decisions without Blender."""
import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / "act_2025_2_1/import_export/fbx_routing.py"
spec = importlib.util.spec_from_file_location("fbx_routing", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
route = module.resolve_route


class RoutingTests(unittest.TestCase):
    def test_act_unity(self):
        self.assertEqual(route("FBX", "ACT", "UNITY"), ("ACT", "UNITY", ""))

    def test_act_pre_rotated_uses_same_writer_and_preparation(self):
        self.assertEqual(route("FBX", "ACT", "UNITY_PRE_ROTATED"), ("ACT", "UNITY", ""))

    def test_native_presets_unchanged(self):
        for target in ("UNITY", "UNITY_PRE_ROTATED", "UNREAL"):
            self.assertEqual(route("FBX", "BLENDER", target), ("BLENDER", target, ""))

    def test_act_unreal_is_rejected(self):
        result = route("FBX", "ACT", "UNREAL")
        self.assertEqual(result.backend, "ACT")
        self.assertTrue(result.error)

    def test_non_fbx_unaffected(self):
        for fmt in ("OBJ", "GLTF"):
            self.assertEqual(route(fmt, "ACT", "UNREAL"), ("NONE", "UNREAL", ""))

    def test_unknown_backend_rejected(self):
        self.assertTrue(route("FBX", "UNKNOWN", "UNITY").error)


if __name__ == "__main__":
    unittest.main()
