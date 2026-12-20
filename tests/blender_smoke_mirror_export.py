# SPDX-License-Identifier: GPL-3.0-or-later
"""Run in Blender 5.3 with -b --factory-startup --python-exit-code 1 --python tests/blender_smoke_mirror_export.py."""
from pathlib import Path
import sys
import tempfile

import bpy

if not bpy.app.background:
    raise RuntimeError("Run this test in a fresh background Blender process")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
bpy.ops.preferences.addon_enable(module="act_2025_2_1")


def cube(location):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    return bpy.context.object


def clear_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()


def stair_points(objects):
    # The reference cube is at X = 0. Isolate the stairs even after joining.
    points = set()
    for obj in objects:
        for vertex in obj.data.vertices:
            p = obj.matrix_world @ vertex.co
            if p.x < -1:
                points.add(tuple(round(c, 4) for c in p))
    return points


def check_export(directory, reference_first, combine):
    clear_scene()
    ctx = bpy.context
    # The reference and stairs share the same world axes before export.
    if reference_first:
        reference = cube((0, 0, 0))
    stairs = cube((-4, -0.5, 0.5))
    if not reference_first:
        reference = cube((0, 0, 0))

    array = stairs.modifiers.new("Array", "ARRAY")
    array.count = 3
    array.relative_offset_displace = (1, 0, 1)
    mirror = stairs.modifiers.new("Mirror", "MIRROR")
    mirror.use_axis = (False, True, False)
    mirror.mirror_object = reference
    bpy.ops.object.select_all(action="SELECT")
    ctx.view_layer.objects.active = stairs
    assert (ctx.selected_objects[0] == reference) == reference_first
    expected = stair_points([stairs.evaluated_get(ctx.evaluated_depsgraph_get())])
    assert {p[1] for p in expected} == {-1, 0, 1}
    path = directory / (stairs.users_collection[0].name + ".fbx")

    act = ctx.scene.act
    act.export_mode = "COLLECTION"
    act.export_format = "FBX"
    act.export_target_engine = "UNITY_PRE_ROTATED"
    act.fbx_backend = "ACT"
    act.fbx_clean_transforms = True
    act.apply_rot = act.apply_scale = True
    act.use_collection_instance_offset = True
    act.export_combine_meshes = combine
    act.custom_export_path = True
    act.export_path = str(directory)
    status = bpy.ops.object.act_export()
    assert "FINISHED" in status, status
    restored = ctx.view_layer.objects.active
    assert [m.type for m in restored.modifiers] == ["ARRAY", "MIRROR"]
    assert stair_points([restored.evaluated_get(ctx.evaluated_depsgraph_get())]) == expected
    clear_scene()
    status = bpy.ops.wm.fbx_import(filepath=str(path))
    assert "FINISHED" in status, status
    meshes = [o for o in ctx.scene.objects if o.type == "MESH"]
    assert len(meshes) == (1 if combine else 2)
    actual = stair_points(meshes)
    assert actual == expected, (reference_first, combine, expected - actual, actual - expected)


for reference_first in (True, False):
    for combine in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            check_export(Path(tmp), reference_first, combine)
print("Mirror export passed for both object orders with Combine on and off.")
