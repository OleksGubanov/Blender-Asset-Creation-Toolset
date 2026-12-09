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

    def test_matrix_validation(self):
        a = [[float(i == j) for j in range(4)] for i in range(4)]
        b = [r[:] for r in a]
        b[1][3] = 0.00001
        self.assertTrue(fix.matrix_matches(a, b))
        b[1][3] = 0.01
        self.assertFalse(fix.matrix_matches(a, b))


if __name__ == "__main__":
    unittest.main()
