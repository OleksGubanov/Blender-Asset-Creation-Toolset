# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with Blender --background --factory-startup --python-exit-code 1.

Real native-export + postprocessor fixture, not ACT GUI/Unity acceptance.
"""
from pathlib import Path
import sys
import tempfile
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'act_2025_2_1/import_export'))
from fbx_shared_meshes import Document, optimize_file, source_groups

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
bpy.ops.mesh.primitive_cube_add()
base = bpy.context.object
base.name = 'Cube_Base'
mesh = base.data
mesh.name = 'ACT_Shared_Source.007'
materials = [bpy.data.materials.new(n) for n in ['Main', 'Second', 'Main_T1', 'Second_T2', 'Unused']]
mesh.materials.append(materials[0])
mesh.materials.append(materials[1])
for p in mesh.polygons:
    p.material_index = int(p.normal.z < 0.99)
objects = [base]
for i in range(1, 4):
    ob = base.copy()
    ob.name = 'Cube_Variant_%d' % i
    bpy.context.collection.objects.link(ob)
    ob.location.x = 3 * i
    objects.append(ob)
for obj, ids in [(objects[1], (2, 3)), (objects[2], (2, None)), (objects[3], (None, 3))]:
    for i, mat in enumerate(ids):
        if mat is not None:
            obj.material_slots[i].link = 'OBJECT'
            obj.material_slots[i].material = materials[mat]

def snapshot():
    return [(o.name, o.data.as_pointer(), tuple((s.link, s.material.name if s.material else None)
                                                for s in o.material_slots), tuple(o.location)) for o in objects]

def material_edges(doc):
    mids = {n.values()[0] for n in doc.root(b'Objects').children if n.name == b'Material'}
    return [n.values() for n in doc.root(b'Connections').children if n.values()[1] in mids]

with tempfile.TemporaryDirectory() as tmp:
    for case in ('base', 'empty_unused', 'filled_unused'):
        if case == 'empty_unused':
            # An unused slot belongs to the shared slot layout. A per-object override can differ.
            mesh.materials.append(None)
        elif case == 'filled_unused':
            objects[1].material_slots[2].link = 'OBJECT'
            objects[1].material_slots[2].material = materials[4]
        expected = snapshot()
        for obj in objects:
            obj.select_set(True)
        p = Path(tmp) / (case + '.fbx')
        result = bpy.ops.export_scene.fbx(filepath=str(p), use_selection=True,
                                          use_mesh_modifiers=False, use_triangles=False,
                                          bake_anim=False)
        assert 'FINISHED' in result, result
        before = Document.read(p.read_bytes())
        stats = optimize_file(p, source_groups(objects))
        after = Document.read(p.read_bytes())
        assert stats['after'] == 1, (case, stats)
        if stats['merged']:
            geometry = next(n for n in after.root(b'Objects').children if n.name == b'Geometry' and n.values()[2] == b'Mesh')
            assert geometry.values()[1] == mesh.name.encode('utf-8') + b'\0\1Geometry', (case, geometry.values())
        assert material_edges(before) == material_edges(after), case
        assert snapshot() == expected, 'Source scene changed'
        print('[ACT real FBX smoke]', case, stats)
print('Real native FBX smoke passed. Unity and ACT UI still need validation.')
