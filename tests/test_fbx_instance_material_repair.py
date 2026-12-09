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

    def test_mixed_object_and_evaluated_material_ids(self):
        original = NS(name="Wall_T4", as_pointer=lambda: 42)
        evaluated = NS(name="Wall_T4", as_pointer=lambda: 99, original=original)
        other = NS(name="Trim", as_pointer=lambda: 43)
        source = NS(name="Wall", data=NS(shape_keys=None),
                    modifiers=[NS(type="NODES", show_viewport=True, show_render=True)],
                    material_slots=[NS(link="OBJECT", material=original)],
                    evaluated_get=lambda dg: NS(is_evaluated=True, type="MESH",
                                                 data=NS(materials=[None, evaluated, other])))
        self.assertEqual(repair.expected_materials(source, object()), ("Wall_T4", "Trim"))
        source.material_slots[0].link = "DATA"
        self.assertEqual(repair.expected_materials(source, object()), ("Wall_T4", "Trim"))
        source.modifiers.clear()
        source.material_slots[0].link = "OBJECT"
        self.assertEqual(repair.expected_materials(source, object()), ("Wall_T4",))

    def test_distinct_original_material_ids_still_rejected(self):
        first = NS(name="Wall_T4", as_pointer=lambda: 42)
        second = NS(name="Wall_T4", as_pointer=lambda: 43)
        with self.assertRaisesRegex(RuntimeError, "ambiguous material names"):
            repair.canonical_material_names([first, second], "Wall")

    def test_integrated_scope_and_disabled_noop(self):
        from unittest.mock import patch
        settings = NS(export_format="FBX", export_mode="COLLECTION", export_target_engine="UNITY",
                      export_combine_meshes=False, delete_mats_before_export=False,
                      triangulate_before_export=False, apply_rot=False, apply_scale=False)
        root = NS(type="EMPTY", instance_type="COLLECTION", instance_collection=object())
        context = NS(scene=NS(act=settings), selected_objects=[root])
        with patch.object(repair, "snapshot_plan", return_value=({"A": (1, ("T1",))}, {"A": (2, "Mesh")})) as snapshot:
            self.assertEqual(repair.prepare_export(context, None), (None, None, None))
            snapshot.assert_not_called()
            for flag in ("apply_rot", "apply_scale", "export_combine_meshes",
                         "delete_mats_before_export", "triangulate_before_export"):
                setattr(settings, flag, True)
                self.assertEqual(repair.prepare_export(context, {}), ({}, None, None))
                setattr(settings, flag, False)
            snapshot.assert_not_called()
            self.assertEqual(repair.prepare_export(context, {}),
                             ({"A": (2, "Mesh")}, {"A": (1, ("T1",))}, None))
            snapshot.assert_called_once()
            context.selected_objects = [NS(type="MESH")]
            self.assertEqual(repair.prepare_export(context, {}), ({}, None, None))
        self.assertIsNone(repair.postprocess_file("does-not-exist.fbx", None))

    def test_integrated_failure_keeps_native_and_skips_optimizer(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "test.fbx"
            doc, plan = fixture()
            with path.open("wb") as stream:
                doc.write(stream)
            original = path.read_bytes()
            plan["B|Wall|Dupli|"] = (99, ("Wall_T1",))
            with patch.object(fbx, "optimize_file") as optimize:
                report = repair.postprocess_file(str(path), {"A": (1, "Mesh")}, plan)
                self.assertTrue(report["repair_error"])
                self.assertEqual(path.read_bytes(), original)
                report = repair.postprocess_file(str(path), {"A": (1, "Mesh")}, None, "snapshot failed")
                self.assertTrue(report["repair_error"])
                self.assertEqual(path.read_bytes(), original)
                optimize.assert_not_called()

    def test_integrated_37_instances_four_final_meshes(self):
        # Reproduce the final production graph: material variants merge; distinct basement shapes stay split.
        specs = [(1, 12, 101, "T1", 1), (2, 3, 101, "T4", 1),
                 (3, 4, 102, "T1", 2), (4, 2, 102, "T4", 2),
                 (5, 12, 103, "Basement", 3), (6, 4, 103, "Basement", 4)]
        mats = {"T1": 10, "T4": 11, "Basement": 12}
        objects = [node(b"Material", uid, name.encode() + b"\x00\x01Material", b"")
                   for name, uid in mats.items()]
        links, plan, groups = [], {}, {}
        mid = 1000
        for gid, count, group, material, shape in specs:
            geom = mesh(gid, f"Mesh.{gid:03}".encode())
            geom.children.append(array(b"TestShape", [shape]))
            objects.append(geom)
            for index in range(count):
                name = f"Instance_{gid}_{index}|Source_{gid}|Dupli|"
                objects.append(node(b"Model", mid, name.encode() + b"\x00\x01Model", b"Mesh"))
                links.append(node(b"C", b"OO", gid, mid))
                if gid != 1 or index == 0:
                    links.append(node(b"C", b"OO", mats[material], mid))
                plan[name] = (gid, (material,))
                groups[name] = (group, f"SourceMesh_{group}")
                mid += 1
        def count_node(value):
            return fbx.Node(b"Count", 1, b"I" + struct.pack("<i", value))
        geom_type = node(b"ObjectType", b"Geometry")
        geom_type.children = [count_node(6)]
        geom_type.sentinel = True
        doc = fbx.Document(7400, [
            fbx.Node(b"Definitions", 0, b"", [count_node(len(objects)), geom_type], True),
            fbx.Node(b"Objects", 0, b"", objects, True),
            fbx.Node(b"Connections", 0, b"", links, True),
        ])
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "test.fbx"
            with path.open("wb") as stream:
                doc.write(stream)
            result = repair.postprocess_file(str(path), groups, plan)
            self.assertEqual((result["before"], result["after"], result["merged"]), (6, 4, 2))
            self.assertEqual(result["split_groups"], 1)
            self.assertEqual(result["repaired_models"], 11)
            final = fbx.Document.read(path.read_bytes())
            audit = repair.instances.audit_document(final, {n: mats for n, (_, mats) in plan.items()})
            self.assertEqual(audit["mesh_models"], 37)
            self.assertEqual(audit["unique_geometry"], 4)
            self.assertEqual(audit["material_assignments"], {"T1": 16, "T4": 5, "Basement": 16})
            self.assertEqual(audit["material_mismatches"], [])
            self.assertEqual(audit["without_material_links"], [])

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
