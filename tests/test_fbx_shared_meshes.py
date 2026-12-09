# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic binary fixtures, not a Blender/Unity runtime test."""
import io
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

# Run standalone beside module, or from the ACT repository root.
root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / '../act_2025_2_1/import_export'))
from fbx_shared_meshes import (Document, Node, UnsupportedFBX, scalar,
                              optimize_file, optimize_document, record_signature,
                              source_groups)


def n(name, *values, children=()):
    return Node(name, len(values), scalar(*values), list(children), bool(children))


def i(name, value):
    return Node(name, 1, b'I' + struct.pack('<i', value))


def ia(name, values, compressed=False):
    raw = struct.pack('<' + 'i' * len(values), *values)
    body = zlib.compress(raw) if compressed else raw
    return Node(name, 1, b'i' + struct.pack('<III', len(values), int(compressed), len(body)) + body)


def mesh(uid, indices=(0, 1), vertex=1, mapping=b'ByPolygon', compressed=False):
    children = [ia(b'Vertices', [vertex, 2, 3]), ia(b'PolygonVertexIndex', [0, 1, -3, 0, 2, -4]),
                Node(b'LayerElementMaterial', 1, b'I' + struct.pack('<i', 0), [
                    i(b'Version', 101), n(b'Name', b''), n(b'MappingInformationType', mapping),
                    n(b'ReferenceInformationType', b'IndexToDirect'), ia(b'Materials', indices, compressed),
                ], True), n(b'Layer', 0)]
    return n(b'Geometry', uid, ('mesh%d' % uid).encode()+b'\0\1Geometry', b'Mesh', children=children)


def fixture(version=7400, indices=None, vertices=None, mats=None, extra=(), mappings=None):
    indices = indices or [(0, 1)] * 4
    vertices = vertices or [1] * 4
    mats = mats or [(101, 102), (103, 104), (103, 102), (101, 104)]
    mappings = mappings or [b'ByPolygon'] * 4
    count = len(indices)
    geoms = [mesh(10+j, indices[j], vertices[j], mappings[j], j % 2 == 1) for j in range(count)]
    models = [n(b'Model', 20+j, ('Cube%d' % j).encode()+b'\0\1Model', b'Mesh',
                children=[n(b'Properties70', b'unchanged')]) for j in range(count)]
    materials = [n(b'Material', k, ('mat%d' % k).encode(), b'') for k in sorted({k for m in mats for k in m})]
    conns = []
    for j, matlist in enumerate(mats):
        conns += [n(b'C', b'OO', 10+j, 20+j), n(b'C', b'OO', 20+j, 0)]
        conns += [n(b'C', b'OO', k, 20+j) for k in matlist]
    conns += list(extra)
    objects = geoms + models + materials
    doc = Document(version, [n(b'Definitions', children=[i(b'Count', len(objects)),
                   n(b'ObjectType', b'Geometry', children=[i(b'Count', count)])]),
                   n(b'Objects', children=objects), n(b'Connections', children=conns)])
    return doc, {'Cube%d' % j: (1, 'mesh10') for j in range(count)}


def data(doc):
    f = io.BytesIO()
    doc.write(f)
    return f.getvalue()


def geometry_ids(doc):
    return [x.values()[0] for x in doc.root(b'Objects').children if x.name == b'Geometry']


def material_edges(doc):
    return [x.values() for x in doc.root(b'Connections').children if x.values()[1] >= 101]


class SharedTests(unittest.TestCase):
    def run_fixture(self, doc, groups):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'test.fbx'
            original = data(doc)
            f.write_bytes(original)
            result = optimize_file(f, groups)
            out = Document.read(f.read_bytes())
            self.assertEqual(material_edges(out), material_edges(doc))
            self.assertEqual(len(geometry_ids(out)), result['after'])
            self.assertEqual(len(list(Path(d).iterdir())), 1)
            if result['merged'] == 0:
                self.assertEqual(f.read_bytes(), original)
            return result, out

    def test_four_variants(self):
        for version in (7400, 7500):
            with self.subTest(version=version):
                d, g = fixture(version)
                r, out = self.run_fixture(d, g)
                self.assertEqual((r['before'], r['after']), (4, 1))
                self.assertEqual([x.values()[1:] for x in out.root(b'Connections').children
                                  if 10 <= x.values()[1] < 14], [[10, 20+j] for j in range(4)])
                self.assertEqual(out.root(b'Definitions').child(b'Count').values()[0],
                                 d.root(b'Definitions').child(b'Count').values()[0]-3)
                self.assertEqual([record_signature(x) for x in out.root(b'Objects').children if x.name == b'Model'],
                                 [record_signature(x) for x in d.root(b'Objects').children if x.name == b'Model'])

    def test_unused_third_material(self):
        d, g = fixture(mats=[(101, 102), (103, 104, 105), (103, 102), (101, 104)])
        r, _ = self.run_fixture(d, g)
        self.assertEqual(r['after'], 1)

    def test_unused_empty_slot_already_skipped_by_exporter(self):
        d, g = fixture()
        r, _ = self.run_fixture(d, g)
        self.assertEqual(r['after'], 1)

    def test_all_same_equivalence(self):
        d, g = fixture(indices=[(0,), (0, 0), (0, 0), (0,)],
                       mappings=[b'AllSame', b'ByPolygon', b'ByPolygon', b'AllSame'])
        r, _ = self.run_fixture(d, g)
        self.assertEqual(r['after'], 1)

    def test_repeat_material_different_partition_not_merged(self):
        d, g = fixture(indices=[(0, 1), (0,), (0, 1), (0, 1)],
                       mappings=[b'ByPolygon', b'AllSame', b'ByPolygon', b'ByPolygon'],
                       mats=[(101, 102), (104,), (103, 102), (101, 104)])
        r, _ = self.run_fixture(d, g)
        self.assertEqual(r['after'], 2)
        self.assertEqual(r['split_groups'], 1)
        self.assertIn('Cube1', r['split_objects'])

    def test_distinct_vertices(self):
        d, g = fixture(vertices=[1, 2, 1, 1])
        r, _ = self.run_fixture(d, g)
        self.assertEqual(r['after'], 2)

    def test_different_source_identity(self):
        d, g = fixture()
        g['Cube1'] = (2, 'mesh11')
        r, _ = self.run_fixture(d, g)
        self.assertEqual(r['after'], 2)

    def test_unknown_model(self):
        d, g = fixture()
        g.pop('Cube1')
        r, _ = self.run_fixture(d, g)
        self.assertEqual(r['after'], 2)

    def test_incoming_dependency(self):
        d, g = fixture(extra=[n(b'C', b'OO', 500, 11)])
        r, _ = self.run_fixture(d, g)
        self.assertEqual(r['after'], 2)
        self.assertTrue(r['skips'])

    def test_bad_material_index(self):
        d, g = fixture(indices=[(0, 1), (0, 9), (0, 1), (0, 1)])
        r, _ = self.run_fixture(d, g)
        self.assertEqual(r['after'], 2)
        self.assertTrue(r['skips'])

    def test_no_material(self):
        d, g = fixture(mats=[()] * 4)
        for x in d.root(b'Objects').children:
            if x.name == b'Geometry':
                x.children[:] = [c for c in x.children if c.name != b'LayerElementMaterial']
        r, _ = self.run_fixture(d, g)
        self.assertEqual(r['after'], 1)

    def test_unknown_footer_atomic(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'bad.fbx'
            doc, g = fixture()
            raw = data(doc)[:-1] + b'X'
            p.write_bytes(raw)
            with self.assertRaises(UnsupportedFBX):
                optimize_file(p, g)
            self.assertEqual(p.read_bytes(), raw)

    def test_missing_definitions_atomic(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'bad.fbx'
            doc, g = fixture()
            doc.roots = doc.roots[1:]
            raw = data(doc)
            p.write_bytes(raw)
            with self.assertRaises(UnsupportedFBX):
                optimize_file(p, g)
            self.assertEqual(p.read_bytes(), raw)

    def test_noop_and_idempotence(self):
        doc, g = fixture()
        self.assertEqual(optimize_document(doc, g)['after'], 1)
        self.assertEqual(optimize_document(doc, g)['merged'], 0)

    def test_restore_exact_source_name_after_merge(self):
        for version in (7400, 7500):
            with self.subTest(version=version):
                d, g = fixture(version)
                g = {name: (1, 'Wall_\u00e9.007') for name in g}
                r, out = self.run_fixture(d, g)
                self.assertEqual((r['after'], r['renamed']), (1, 1))
                geometry = next(x for x in out.root(b'Objects').children if x.name == b'Geometry')
                self.assertEqual(geometry.values(), [10, 'Wall_\u00e9.007'.encode('utf-8')+b'\0\1Geometry', b'Mesh'])
                original = next(x for x in d.root(b'Objects').children if x.name == b'Geometry')
                self.assertEqual([record_signature(x) for x in geometry.children],
                                 [record_signature(x) for x in original.children])
                self.assertEqual(optimize_document(out, g)['renamed'], 0)

    def test_restore_source_name_does_not_collide(self):
        d, g = fixture()
        g = {name: (1, 'mesh11') for name in g}
        g['Cube1'] = (2, 'mesh11')
        r, out = self.run_fixture(d, g)
        self.assertEqual((r['after'], r['renamed']), (2, 0))
        self.assertEqual([x.values()[1] for x in out.root(b'Objects').children if x.name == b'Geometry'],
                         [b'mesh10\0\1Geometry', b'mesh11\0\1Geometry'])

    def test_split_group_keeps_geometry_names(self):
        d, g = fixture(vertices=[1, 2, 1, 1])
        g = {name: (1, 'Original') for name in g}
        r, out = self.run_fixture(d, g)
        self.assertEqual((r['after'], r['renamed'], r['split_groups']), (2, 0, 1))
        self.assertEqual([x.values()[1] for x in out.root(b'Objects').children if x.name == b'Geometry'],
                         [b'mesh10\0\1Geometry', b'mesh11\0\1Geometry'])

    def test_groups_snapshot(self):
        from types import SimpleNamespace as NS
        a = NS(as_pointer=lambda: 1, name='Original.003')
        b = NS(as_pointer=lambda: 2, name='Other')
        objs = [NS(type='MESH', name=n, data=m) for n, m in [('A', a), ('B', a), ('C', b)]]
        groups = source_groups(objs)
        a.name = 'Temporary'
        self.assertEqual(groups, {'A': (1, 'Original.003'), 'B': (1, 'Original.003')})


if __name__ == '__main__':
    unittest.main()
