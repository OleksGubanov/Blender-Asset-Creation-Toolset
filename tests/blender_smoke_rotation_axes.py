# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/blender_smoke_rotation_axes.py."""
import json
from math import pi
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory

import bpy
from mathutils import Matrix, Vector

assert bpy.app.background
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.preferences.addon_enable(module="act_2025_2_1")
from act_2025_2_1.import_export import fbx_shared_meshes as fbx

ctx = bpy.context
act = ctx.scene.act
act.custom_export_path = True
act.apply_loc = True
act.apply_scale = False
act.fbx_clean_transforms = True
act.export_combine_meshes = False
act.export_combine_instances = False
act.export_mode = "INDIVIDUAL"
act.apply_rot = False
assert act.object_rotation == "KEEP" and act.convert_axes
act.apply_rot = True
assert act.object_rotation == "APPLY"

mesh = bpy.data.meshes.new("Wall")
mesh.from_pydata([(0, 0, 0), (3, 0, 0), (3, 0.15, 2), (0, 0, 2)], [], [(0, 1, 2, 3)])
wall = bpy.data.objects.new("Wall", mesh)
ctx.collection.objects.link(wall)
ctx.view_layer.objects.active = wall
wall.select_set(True)
wall.location = (8, 7, 1)
wall.scale = (1, 2, 1)


def signature(path):
    """Compare geometry and transforms, excluding generated IDs, paths and timestamps."""
    data = path.read_bytes()
    if path.suffix == ".obj":
        return [line for line in data.splitlines() if line.startswith(b"v ")]
    if path.suffix == ".glb":
        end = 20 + struct.unpack_from("<I", data, 12)[0]
        return json.loads(data[20:end])["nodes"], data[end:]
    doc = fbx.Document.read(data)
    models, geometry = [], []
    for node in doc.root(b"Objects").children:
        if node.name == b"Model":
            models.append([bytes(p.props) for p in node.child(b"Properties70").children
                           if b"Lcl " in bytes(p.props)])
        if node.name == b"Geometry":
            geometry.append(bytes(node.child(b"Vertices").props))
    axes = [bytes(p.props) for p in doc.root(b"GlobalSettings").child(b"Properties70").children
            if b"Axis" in bytes(p.props)]
    assert models and geometry and axes
    return models, geometry, axes


def export():
    ctx.view_layer.update()
    before = {o: o.matrix_world.copy() for o in ctx.scene.objects}
    verts = [v.co.copy() for v in mesh.vertices]
    with TemporaryDirectory() as folder:
        act.export_path = folder
        assert bpy.ops.object.act_export() == {"FINISHED"}
        paths = [p for p in Path(folder).iterdir() if p.suffix != ".mtl"]
        assert len(paths) == 1, paths
        result = signature(paths[0])
    assert set(ctx.scene.objects) == set(before) and wall.data == mesh
    assert all(o.matrix_world == ref for o, ref in before.items())
    assert [v.co for v in mesh.vertices] == verts
    return result


routes = [
    ("FBX", "ACT", "UNITY"), ("FBX", "ACT", "UNITY_PRE_ROTATED"),
    ("FBX", "BLENDER", "UNITY"), ("FBX", "BLENDER", "UNITY_PRE_ROTATED"),
    ("FBX", "BLENDER", "UNREAL"), ("OBJ", "BLENDER", "UNITY"), ("GLTF", "BLENDER", "UNITY"),
]
for fmt, backend, target in routes:
    act.export_format, act.fbx_backend, act.export_target_engine = fmt, backend, target
    results = []
    for convert in (True, False):
        act.convert_axes = convert
        wall.rotation_euler.z = 0
        act.object_rotation = "APPLY"
        reference = export()
        wall.rotation_euler.z = pi
        act.object_rotation = "CLEAR"
        assert export() == reference, (fmt, backend, target, convert)
        assert abs(wall.rotation_euler.z - pi) < 1e-5
        act.object_rotation = "KEEP"
        keep = export()
        act.object_rotation = "APPLY"
        applied = export()
        assert keep != reference and applied != reference
        if fmt != "OBJ":
            assert keep != applied
        results.append(reference)
    assert results[0] != results[1], (fmt, backend, target)
    print("PASS rotation and axes", fmt, backend, target)

# Clearing a mirror must retain the signed scale and must not reintroduce
# a 180-degree object rotation through ambiguous matrix decomposition.
act.export_format, act.fbx_backend, act.export_target_engine = "FBX", "ACT", "UNITY"
act.convert_axes = True
wall.scale.x = -1
for apply_scale in (False, True):
    act.apply_scale = apply_scale
    wall.rotation_euler.z = 0
    act.object_rotation = "APPLY"
    expected = export()
    wall.rotation_euler.z = pi
    act.object_rotation = "CLEAR"
    assert export() == expected
wall.scale.x = 1
act.apply_scale = False

# A rotated assembly must move as a whole. Check actual exported transforms
# against an unrotated root, with and without Combine All Meshes.
child = bpy.data.objects.new("Trim", mesh)
ctx.collection.objects.link(child)
child.parent = wall
child.matrix_parent_inverse = Matrix.Translation(Vector((0.5, 0.25, 0)))
child.location = (2, 0, 1)
child.rotation_euler.x = 0.25
child.select_set(True)
for mode in ("PARENT", "COLLECTION", "ALL"):
    act.export_mode = mode
    for join in (False, True):
        act.export_combine_meshes = join
        act.fbx_preserve_shared_meshes = not join
        act.object_rotation = "KEEP"
        wall.rotation_euler.z = 0
        expected = export()
        act.object_rotation = "CLEAR"
        wall.rotation_euler.z = pi
        result = export()
        assert result == expected, (mode, join)
        assert len(result[1]) == 1 and len(result[0]) == (1 if join else 2)
print("PASS shared mesh, hierarchy and joined exports")
