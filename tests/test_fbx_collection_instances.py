# SPDX-License-Identifier: GPL-3.0-or-later
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest

ROOT = Path(__file__).resolve().parents[1] / "act_2025_2_1/import_export"
def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module

fix = load("fbx_collection_instances")
fbx = load("fbx_shared_meshes")


def node(kind, *values):
    return fbx.Node(kind, len(values), fbx.scalar(*values))


def fixture():
    objects = [
        node(b"Geometry", 1, b"Shared\x00\x01Geometry", b"Mesh"),
        node(b"Material", 2, b"Wall_T1\x00\x01Material", b""),
        node(b"Model", 3, b"A|Wall|Dupli|1\x00\x01Model", b"Mesh"),
        node(b"Model", 4, b"B|Wall|Dupli|2\x00\x01Model", b"Mesh"),
        node(b"Model", 5, b"Other\x00\x01Model", b"Mesh"),
    ]
    connections = [node(b"C", b"OO", 1, i) for i in (3, 4, 5)]
    connections.append(node(b"C", b"OO", 2, 3))
    return fbx.Document(7400, [
        fbx.Node(b"Objects", 0, b"", objects),
        fbx.Node(b"Connections", 0, b"", connections),
    ])


class InstanceTests(unittest.TestCase):
    def test_native_audit(self):
        doc = fixture()
        before = [fbx.record_signature(n) for n in doc.roots]
        audit = fix.audit_document(doc)
        self.assertEqual(audit["mesh_models"], 2)
        self.assertEqual(audit["unique_geometry"], 1)
        self.assertEqual(audit["without_material_links"], ["B|Wall|Dupli|2"])
        self.assertEqual(audit["material_assignments"], {"Wall_T1": 1})
        self.assertEqual(before, [fbx.record_signature(n) for n in doc.roots])

    def test_expected_slots_and_missing_models(self):
        audit = fix.audit_document(fixture(), {
            "A|Wall|Dupli|1": ("Wall_T1",),
            "B|Wall|Dupli|2": ("Wall_T1",),
            "Missing": ("Wall_T1",),
        })
        self.assertEqual(audit["missing_models"], ["Missing"])
        self.assertEqual(audit["material_mismatches"],
                         [("B|Wall|Dupli|2", ("Wall_T1",), ())])

    def test_material_order(self):
        a, b = NS(name="A"), NS(name="B")
        self.assertEqual(fix.material_names([None, b, a, b]), ("B", "A"))

    def test_gating(self):
        settings = NS(export_format="FBX", export_mode="COLLECTION",
                      export_target_engine="UNITY", export_combine_meshes=False,
                      delete_mats_before_export=False, triangulate_before_export=False,
                      apply_rot=False, apply_scale=False, fbx_realize_collection_instances=True)
        self.assertTrue(fix.enabled(settings))
        for key in ("export_combine_meshes", "delete_mats_before_export",
                    "triangulate_before_export", "apply_rot", "apply_scale"):
            setattr(settings, key, True)
            self.assertFalse(fix.enabled(settings))
            setattr(settings, key, False)
        settings.fbx_realize_collection_instances = False
        self.assertFalse(fix.enabled(settings))
        settings.export_mode = "ALL"
        self.assertFalse(fix.visible(settings))

    def test_repair_takes_priority_over_realize(self):
        settings = NS(export_format="FBX", export_mode="COLLECTION",
                      export_target_engine="UNITY", export_combine_meshes=False,
                      delete_mats_before_export=False, triangulate_before_export=False,
                      apply_rot=False, apply_scale=False, fbx_realize_collection_instances=True,
                      fbx_repair_instance_materials=True)
        self.assertTrue(fix.repair_enabled(settings))
        self.assertFalse(fix.enabled(settings))
        settings.fbx_repair_instance_materials = False
        self.assertTrue(fix.enabled(settings))
        settings.fbx_repair_instance_materials = True
        settings.apply_rot = True
        self.assertFalse(fix.repair_enabled(settings))

    def test_evaluated_materials_keep_object_overrides(self):
        a, b, c, d = (NS(name=n) for n in ("A", "B", "C", "D"))
        source = NS(material_slots=[NS(link="DATA", material=a),
                                    NS(link="OBJECT", material=b)])
        evaluated = NS(materials=[c, d, a])
        self.assertEqual(fix.effective_evaluated_materials(source, evaluated), (c, b, a))
        self.assertEqual(evaluated.materials, [c, d, a])
        self.assertEqual(fix.effective_evaluated_materials(source, NS(materials=[c])), (c,))

    def test_disabled_modifiers_use_original_mesh(self):
        mesh = object()
        materials = (object(),)
        source = NS(data=mesh, modifiers=[NS(show_viewport=False)])
        owned = []
        self.assertEqual(fix.prepare_source_mesh(source, materials, None, owned),
                         (mesh, materials))
        self.assertEqual(owned, [])

    def test_active_modifier_snapshots_evaluated_mesh(self):
        from unittest.mock import Mock, patch
        source_mesh, evaluated_mesh = object(), NS(materials=[NS(name="Evaluated")])
        evaluated = NS(is_evaluated=True)
        source = NS(data=source_mesh, modifiers=[NS(show_viewport=True)],
                    material_slots=[], evaluated_get=Mock(return_value=evaluated))
        depsgraph = object()
        meshes = NS(new_from_object=Mock(return_value=evaluated_mesh))
        owned = []
        with patch.dict(sys.modules, {"bpy": NS(data=NS(meshes=meshes))}):
            mesh, materials = fix.prepare_source_mesh(source, (), depsgraph, owned)
        self.assertIs(mesh, evaluated_mesh)
        self.assertIs(source.data, source_mesh)
        self.assertEqual(materials, tuple(evaluated_mesh.materials))
        self.assertEqual(owned, [evaluated_mesh])
        meshes.new_from_object.assert_called_once_with(
            evaluated, preserve_all_data_layers=True, depsgraph=depsgraph)

    def test_matrix_validation(self):
        a = [[float(i == j) for j in range(4)] for i in range(4)]
        b = [r[:] for r in a]
        b[1][3] = 0.00001
        self.assertTrue(fix.matrix_matches(a, b))
        b[1][3] = 0.01
        self.assertFalse(fix.matrix_matches(a, b))


if __name__ == "__main__":
    unittest.main()
