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



class NormalMetadataTests(unittest.TestCase):
    """Exercise the scoped hook with the encoder's packed property layout."""
    @staticmethod
    def load_utils():
        spec = importlib.util.spec_from_file_location("act_metadata_utils_test", PATH)
        utils = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"bpy": NS()}):
            spec.loader.exec_module(utils)
        return utils

    @staticmethod
    def writer_fixture(existing=None):
        from struct import pack
        def encode(s):
            return pack("<I", len(s)) + s

        def set_prop(props, kind, name, value):
            assert kind == "p_enum"
            props.elems.append(NS(id=b"P", props=[
                encode(name), encode(b"enum"), encode(b""), encode(b""), pack("<i", value),
            ], props_type=bytearray(b"SSSSI"), elems=[]))

        def writer(root, key, scene):
            props = NS(id=b"Properties70", elems=[])
            if existing is not None:
                set_prop(props, "p_enum", b"TextureTypeUse", existing)
            root.elems.append(NS(id=b"Texture", elems=[props]))
            return "original result"

        module = NS(fbx_data_texture_file_elements=writer, elem_props_set=set_prop)
        return module, writer

    def run_hook(self, embed, existing=None):
        from struct import unpack
        utils = self.load_utils()
        module, original = self.writer_fixture(existing)
        root = NS(elems=[])
        keys = ("unrelated_file_name", "looks_like_normal", "height_map")
        scene = NS(data_textures={
            keys[0]: (1, b"NormalMap"),
            keys[1]: (2, b"DiffuseColor"),
            keys[2]: (3, b"Bump"),
        })

        def op(**params):
            self.assertEqual(params, {"path_mode": "COPY", "embed_textures": embed})
            for key in keys:
                self.assertEqual(module.fbx_data_texture_file_elements(root, key, scene),
                                 "original result")
            return {"FINISHED"}

        with patch("importlib.import_module", return_value=module):
            self.assertEqual(utils.export_fbx_with_texture_metadata(
                op, {"path_mode": "COPY", "embed_textures": embed}), {"FINISHED"})
        self.assertIs(module.fbx_data_texture_file_elements, original)
        values = [[unpack("<i", p.props[4])[0] for p in e.elems[0].elems]
                  for e in root.elems]
        return values

    def test_copy_and_embed_mark_only_normal_connection(self):
        for embed in (False, True):
            with self.subTest(embed=embed):
                self.assertEqual(self.run_hook(embed), [[5], [], []])

    def test_existing_standard_property_is_replaced_not_duplicated(self):
        self.assertEqual(self.run_hook(True, 0), [[5], [0], [0]])

    def test_existing_normal_property_is_not_duplicated(self):
        self.assertEqual(self.run_hook(True, 5), [[5], [5], [5]])

    def test_unrecognized_existing_property_is_preserved(self):
        self.assertEqual(self.run_hook(False, 2), [[2], [2], [2]])

    def test_reference_and_default_do_not_import_writer(self):
        utils = self.load_utils()
        for params in ({}, {"path_mode": "AUTO", "embed_textures": False}):
            with patch("importlib.import_module") as loader:
                op = Mock(return_value={"FINISHED"})
                self.assertEqual(utils.export_fbx_with_texture_metadata(op, params), {"FINISHED"})
                op.assert_called_once_with(**params)
                loader.assert_not_called()

    def test_hook_restores_writer_after_export_error(self):
        utils = self.load_utils()
        module, original = self.writer_fixture()
        with patch("importlib.import_module", return_value=module):
            with self.assertRaisesRegex(RuntimeError, "export failure"):
                utils.export_fbx_with_texture_metadata(
                    Mock(side_effect=RuntimeError("export failure")), {"path_mode": "COPY"})
        self.assertIs(module.fbx_data_texture_file_elements, original)

    def test_unavailable_writer_falls_back_to_stock_export(self):
        utils = self.load_utils()
        op = Mock(return_value={"FINISHED"})
        with patch("importlib.import_module", side_effect=ImportError("no legacy exporter")):
            self.assertEqual(utils.export_fbx_with_texture_metadata(
                op, {"path_mode": "COPY"}), {"FINISHED"})
        op.assert_called_once_with(path_mode="COPY")


if __name__ == "__main__":
    unittest.main()
