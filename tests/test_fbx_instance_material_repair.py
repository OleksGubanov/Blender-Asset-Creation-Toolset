# SPDX-License-Identifier: GPL-3.0-or-later
import importlib
from pathlib import Path
import struct
import sys
import tempfile
from types import ModuleType, SimpleNamespace as NS
import unittest

ROOT = Path(__file__).resolve().parents[1] / "act_2025_2_1/import_export"
package = ModuleType("act_instance_repair_test_package")
package.__path__ = [str(ROOT)]
sys.modules[package.__name__] = package
fbx = importlib.import_module(package.__name__ + ".fbx_shared_meshes")
repair = importlib.import_module(package.__name__ + ".fbx_instance_material_repair")


def node(kind, *values):
    return fbx.Node(kind, len(values), fbx.scalar(*values))


def array(kind, values):
    raw = struct.pack("<" + "i" * len(values), *values)
    return fbx.Node(kind, 1, b"i" + struct.pack("<III", len(values), 0, len(raw)) + raw)


def mesh(uid, name, indices=(0,)):
    geom = node(b"Geometry", uid, name + b"\x00\x01Geometry", b"Mesh")
    material = node(b"LayerElementMaterial", 0)
    material.children = [
        node(b"MappingInformationType", b"AllSame" if len(indices) == 1 else b"ByPolygon"),
        node(b"ReferenceInformationType", b"IndexToDirect"),
        array(b"Materials", indices),
    ]
    material.sentinel = True
    geom.children = [array(b"PolygonVertexIndex", [-1] * len(indices)), material]
    geom.sentinel = True
    return geom


def fixture(version=7400, multi=False):
    a, b, c = "A|Wall|Dupli|", "B|Wall|Dupli|", "C|Other|Dupli|"
    objects = [
        mesh(1, b"Shared", (0, 1) if multi else (0,)),
        mesh(6, b"Other"),
        node(b"Material", 2, b"Wall_T1\x00\x01Material", b""),
        node(b"Material", 7, b"Wall_T2\x00\x01Material", b""),
        node(b"Model", 3, a.encode() + b"\x00\x01Model", b"Mesh"),
        node(b"Model", 4, b.encode() + b"\x00\x01Model", b"Mesh"),
        node(b"Model", 8, c.encode() + b"\x00\x01Model", b"Mesh"),
        node(b"Model", 5, b"Ordinary\x00\x01Model", b"Mesh"),
    ]
    links = [node(b"C", b"OO", 1, i) for i in (3, 4, 5)]
    links += [node(b"C", b"OO", 6, 8), node(b"C", b"OO", 2, 3),
              node(b"C", b"OO", 7, 8), node(b"C", b"OO", 7, 5)]
    if multi:
        links.append(node(b"C", b"OO", 7, 3))
    doc = fbx.Document(version, [
        fbx.Node(b"Objects", 0, b"", objects, True),
        fbx.Node(b"Connections", 0, b"", links, True),
    ])
    names = ("Wall_T1", "Wall_T2") if multi else ("Wall_T1",)
    return doc, {a: (10, names), b: (10, names), c: (20, ("Wall_T2",))}


def signatures(doc):
    return [fbx.record_signature(n) for n in doc.roots]


class RepairTests(unittest.TestCase):
    def test_missing_only_and_idempotent(self):
        doc, plan = fixture()
        before = signatures(doc)
        links = [fbx.record_signature(n) for n in doc.root(b"Connections").children]
        result = repair.repair_document(doc, plan)
        self.assertEqual(result["added_material_links"], 1)
        self.assertEqual(result["unique_geometry"], 2)
        self.assertEqual(result["repaired_models"], 1)
        self.assertEqual(signatures(doc)[0], before[0])
        self.assertEqual([fbx.record_signature(n) for n in doc.root(b"Connections").children[:-1]], links)
        self.assertEqual(doc.root(b"Connections").children[-1].values(), [b"OO", 2, 4])
        after = signatures(doc)
        self.assertEqual(repair.repair_document(doc, plan)["added_material_links"], 0)
        self.assertEqual(signatures(doc), after)

    def test_ordered_multiple_materials(self):
        doc, plan = fixture(multi=True)
        result = repair.repair_document(doc, plan)
        self.assertEqual(result["added_material_links"], 2)
        self.assertEqual([n.values() for n in doc.root(b"Connections").children[-2:]],
                         [[b"OO", 2, 4], [b"OO", 7, 4]])

    def test_partial_assignment_rejected(self):
        doc, plan = fixture(multi=True)
        doc.root(b"Connections").children.append(node(b"C", b"OO", 2, 4))
        before = signatures(doc)
        with self.assertRaisesRegex(fbx.UnsupportedFBX, "partial or unexpected"):
            repair.repair_document(doc, plan)
        self.assertEqual(signatures(doc), before)

    def test_other_source_is_not_donor(self):
        doc, plan = fixture()
        plan["B|Wall|Dupli|"] = (99, ("Wall_T1",))
        before = signatures(doc)
        with self.assertRaisesRegex(fbx.UnsupportedFBX, "no verified material donor"):
            repair.repair_document(doc, plan)
        self.assertEqual(signatures(doc), before)

    def test_different_geometry_is_not_donor(self):
        doc, plan = fixture()
        links = doc.root(b"Connections").children
        links[1] = node(b"C", b"OO", 6, 4)
        before = signatures(doc)
        with self.assertRaisesRegex(fbx.UnsupportedFBX, "no verified material donor"):
            repair.repair_document(doc, plan)
        self.assertEqual(signatures(doc), before)

    def test_missing_model_and_bad_indices(self):
        doc, plan = fixture()
        plan["Missing|Wall|Dupli|"] = (10, ("Wall_T1",))
        with self.assertRaisesRegex(fbx.UnsupportedFBX, "missing or ambiguous"):
            repair.repair_document(doc, plan)
        doc, plan = fixture()
        doc.root(b"Objects").children[0] = mesh(1, b"Shared", (1,))
        before = signatures(doc)
        with self.assertRaisesRegex(fbx.UnsupportedFBX, "invalid polygon"):
            repair.repair_document(doc, plan)
        self.assertEqual(signatures(doc), before)

    def test_file_roundtrip_and_failure_keeps_original(self):
        for version in (7400, 7500):
            with tempfile.TemporaryDirectory() as temp:
                path = Path(temp) / "test.fbx"
                doc, plan = fixture(version)
                with path.open("wb") as stream:
                    doc.write(stream)
                original = path.read_bytes()
                bad = dict(plan)
                bad["B|Wall|Dupli|"] = (99, ("Wall_T1",))
                with self.assertRaises(fbx.UnsupportedFBX):
                    repair.repair_file(path, bad)
                self.assertEqual(path.read_bytes(), original)
                self.assertEqual(repair.repair_file(path, plan)["added_material_links"], 1)
                changed = path.read_bytes()
                self.assertNotEqual(changed, original)
                self.assertEqual(repair.repair_file(path, plan)["added_material_links"], 0)
                self.assertEqual(path.read_bytes(), changed)

    def test_sixteen_wall_regression(self):
        # Reproduce the reported 12 + 4 wall instances and 14 missing links.
        material = "T_SciFiCity_Buildings_B_Wall_T1"
        objects = [mesh(1, b"Wall_01"), mesh(2, b"Wall_02"),
                   node(b"Material", 3, material.encode() + b"\x00\x01Material", b"")]
        links = []
        plan = {}
        mid = 100
        for gid, count in ((1, 12), (2, 4)):
            for index in range(count):
                name = f"Wall_{gid:02}_T1.{index:03}|SM_Wall_{gid:02}|Dupli|"
                objects.append(node(b"Model", mid, name.encode() + b"\x00\x01Model", b"Mesh"))
                links.append(node(b"C", b"OO", gid, mid))
                if index == 0:
                    links.append(node(b"C", b"OO", 3, mid))
                plan[name] = (gid, (material,))
                mid += 1
        doc = fbx.Document(7400, [
            fbx.Node(b"Objects", 0, b"", objects, True),
            fbx.Node(b"Connections", 0, b"", links, True),
        ])
        before = signatures(doc)[0]
        result = repair.repair_document(doc, plan)
        self.assertEqual(result, {"mesh_models": 16, "unique_geometry": 2,
                                  "already_correct_models": 2, "repaired_models": 14,
                                  "added_material_links": 14})
        self.assertEqual(signatures(doc)[0], before)
        audit = repair.instances.audit_document(doc, {n: mats for n, (_, mats) in plan.items()})
        self.assertEqual(audit["material_assignments"], {material: 16})
        self.assertEqual(audit["without_material_links"], [])
        self.assertEqual(audit["material_mismatches"], [])
        self.assertEqual(repair.repair_document(doc, plan)["added_material_links"], 0)

    def test_native_name(self):
        root = NS(name="Wall.001", library=None)
        source = NS(name="SM_Wall", library=None)
        self.assertEqual(repair.dupli_name(root, source, (0, 2147483647)),
                         "Wall.001|SM_Wall|Dupli|")
        self.assertEqual(repair.dupli_name(root, source, (0, 2, 0, 2147483647)),
                         "Wall.001|SM_Wall|Dupli|0.2")
        source.library = NS(name="library.blend")
        self.assertEqual(repair.dupli_name(root, source, (0,)),
                         "Wall.001|SM_Wall_L_library.blend|Dupli|")


if __name__ == "__main__":
    unittest.main()
