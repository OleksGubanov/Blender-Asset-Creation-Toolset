# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify ACT's actual FBX operator arguments without Blender."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS
import sys
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "act_2025_2_1" / "import_export" / "utils.py"


class TextureModeTests(unittest.TestCase):
    def setUp(self):
        self.act = NS(
            export_format="FBX", export_target_engine="UNITY",
            export_custom_options=True, use_custom_export_scale=False,
            use_custom_export_axes=False, export_loose_edges=False,
            export_tangent_space=False, export_smoothing="OFF",
            export_custom_props=True, export_add_leaf_bones=False,
            export_only_deform_bones=False, export_vc_color_space="LINEAR",
            fbx_texture_mode="REFERENCE",
        )
        self.op = Mock(return_value={"FINISHED"})
        self.op.get_rna_type.return_value = NS(properties={
            k: None for k in (
                "filepath", "use_selection", "apply_scale_options", "add_leaf_bones",
                "colors_type", "use_custom_props", "use_mesh_modifiers", "mesh_smooth_type",
                "use_mesh_edges", "use_tspace", "use_armature_deform_only",
                "global_scale", "axis_forward", "axis_up", "use_space_transform",
                "path_mode", "embed_textures",
            )
        })
        bpy = NS(context=NS(scene=NS(act=self.act)), ops=NS(export_scene=NS(fbx=self.op)))
        spec = importlib.util.spec_from_file_location("act_export_utils_test", PATH)
        self.utils = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"bpy": bpy}):
            spec.loader.exec_module(self.utils)

    def test_modes(self):
        for mode, path_mode, embed in (
            ("REFERENCE", "AUTO", False), ("COPY", "COPY", False), ("EMBED", "COPY", True),
        ):
            with self.subTest(mode=mode):
                self.act.fbx_texture_mode = mode
                self.utils.export_fbx("/tmp/", "Walls")
                kwargs = self.op.call_args.kwargs
                self.assertEqual(kwargs["path_mode"], path_mode)
                self.assertIs(kwargs["embed_textures"], embed)
                self.assertEqual(kwargs["filepath"], "/tmp/Walls.fbx")
                self.assertTrue(kwargs["use_selection"])
                self.assertEqual(kwargs["axis_up"], "Z")

    def test_custom_options_off_keeps_original_arguments(self):
        self.act.export_custom_options = False
        self.act.fbx_texture_mode = "EMBED"
        self.utils.export_fbx("/tmp/", "Walls")
        kwargs = self.op.call_args.kwargs
        self.assertNotIn("path_mode", kwargs)
        self.assertNotIn("embed_textures", kwargs)

    def test_unsupported_arguments_are_filtered(self):
        self.act.fbx_texture_mode = "EMBED"
        self.op.get_rna_type.return_value.properties.pop("embed_textures")
        self.utils.export_fbx("/tmp/", "Walls")
        self.assertNotIn("embed_textures", self.op.call_args.kwargs)


if __name__ == "__main__":
    unittest.main()
