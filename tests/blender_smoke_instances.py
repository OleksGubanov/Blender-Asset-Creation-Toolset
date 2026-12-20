# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with Blender 5.3 in a clean background process, or the bpy wheel."""
from itertools import product
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import bpy

assert bpy.app.background
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.preferences.addon_enable(module="act_2025_2_1")
from act_2025_2_1.import_export import fbx_shared_meshes as fbx, utils

ctx = bpy.context
ctx.preferences.edit.use_global_undo = False
act = ctx.scene.act
assert act.export_combine_instances
act.export_mode = "ALL"
act.export_format = "FBX"
act.fbx_backend = "ACT"
act.export_target_engine = "UNITY_PRE_ROTATED"
act.fbx_clean_transforms = True
act.apply_rot = act.apply_scale = True
act.apply_loc = False
act.custom_export_path = True
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 1))
ref = ctx.object
ref.data.materials.append(bpy.data.materials.new("MatA"))
array = ref.modifiers.new("Array", "ARRAY")
array.count = 2
array.relative_offset_displace = (0, 0, 1)
bpy.ops.mesh.primitive_cube_add(location=(6, 0, 0))
owner = ctx.object
group = owner.modifiers.new("GN", "NODES").node_group = bpy.data.node_groups.new("Test", "GeometryNodeTree")
for io in ("INPUT", "OUTPUT"):
    group.interface.new_socket(name="Geometry", in_out=io, socket_type="NodeSocketGeometry")
node = group.nodes.new
link = group.links.new
source = node("NodeGroupInput")
output = node("NodeGroupOutput")
instancer = node("GeometryNodeInstanceOnPoints")
instancer.inputs["Scale"].default_value = (0.5,) * 3
link(source.outputs[0], instancer.inputs["Points"])
info = node("GeometryNodeObjectInfo")
info.inputs["Object"].default_value = ref
link(info.outputs["Geometry"], instancer.inputs["Instance"])
link(instancer.outputs[0], output.inputs[0])
ctx.view_layer.update()


def state():
    ctx.view_layer.update()
    return (ctx.scene, ctx.view_layer, ctx.object, tuple(ctx.selected_objects),
            tuple((obj, obj.data, obj.parent, tuple(obj.modifiers), obj.matrix_world.copy())
                  for obj in ctx.scene.objects),
            tuple((block, block.users) for seq in (bpy.data.scenes, bpy.data.meshes, bpy.data.materials,
                                                  bpy.data.node_groups, bpy.data.objects) for block in seq),
            tuple(group.nodes), tuple(group.links), info.inputs["Object"].default_value)


def run(error=None):
    before = state()
    try:
        result = bpy.ops.object.act_export()
    except RuntimeError as exc:
        assert error and error.lower() in str(exc).lower(), exc
    else:
        assert not error and result == {"FINISHED"}, (error, result)
    assert before == state(), "Scene changed"


def counts(path):
    doc = fbx.Document.read(path.read_bytes())
    records = doc.root(b"Objects").children
    meshes = [r for r in records if r.name == b"Geometry" and r.values()[2] == b"Mesh"]
    models = [r for r in records if r.name == b"Model" and r.values()[2] == b"Mesh"]
    material_ids = {r.values()[0] for r in records if r.name == b"Material"}
    assigned = {n.values()[2] for n in doc.root(b"Connections").children
                if n.values()[1] in material_ids}
    if material_ids:
        assert all(r.values()[0] in assigned for r in models if b"Instance_" in r.values()[1])
    assert all(b"__ACT" not in r.values()[1] for r in models + meshes)
    return len(models), len(meshes)


with TemporaryDirectory() as tmp:
    act.export_path = tmp
    directory = Path(tmp)
    path = directory / (owner.name + ".fbx")
    for combine, realize, preserve in product((False, True), repeat=3):
        act.export_combine_meshes = combine
        act.export_combine_instances = realize
        act.fbx_preserve_shared_meshes = preserve
        run()
        assert act.export_combine_instances == realize and act.fbx_preserve_shared_meshes == preserve
        expected = (1, 1) if combine or realize else (8, 1 if preserve else 8)
        assert counts(path) == expected, (combine, realize, preserve, counts(path))
    assert list(directory.iterdir()) == [path]
    act.export_mode = "INDIVIDUAL"
    act.export_combine_instances = False
    run()
    assert counts(path) == (8, 1)
    act.export_mode = "ALL"
    act.export_combine_meshes = False
    info.inputs["As Instance"].default_value = True
    run()
    assert counts(path) == (8, 1)
    join = node("GeometryNodeJoinGeometry")
    link(source.outputs[0], join.inputs[0])
    link(instancer.outputs[0], join.inputs[0])
    link(join.outputs[0], output.inputs[0])
    run()
    assert counts(path) == (9, 2)
    realize = node("GeometryNodeRealizeInstances")
    link(join.outputs[0], realize.inputs[0])
    link(realize.outputs[0], output.inputs[0])
    run()
    assert counts(path) == (1, 1)
    link(instancer.outputs[0], output.inputs[0])
    original = path.read_bytes()
    with patch.object(utils, "export_model", side_effect=RuntimeError("test failure")):
        run("test failure")
    act.export_target_engine = "UNREAL"
    run("Unity")
    act.export_target_engine = "UNITY_PRE_ROTATED"
    owner.scale.z = 0
    run("singular")
    owner.scale.z = 1
    assert path.read_bytes() == original
    info.inputs["As Instance"].default_value = False
    ctx.view_layer.update()
    evaluated = ref.evaluated_get(ctx.evaluated_depsgraph_get())
    expected_points = [owner.matrix_world @ (v.co + w.co * 0.5)
                       for v in owner.data.vertices for w in evaluated.data.vertices]
    for split in (False, True):
        act.export_combine_instances = not split
        run()
        bpy.ops.object.select_all(action="DESELECT")
        bpy.ops.wm.fbx_import(filepath=str(path))
        imported = list(ctx.selected_objects)
        actual = [o.matrix_world @ v.co for o in imported if o.type == "MESH" for v in o.data.vertices]
        assert len(actual) == len(expected_points) == 128
        assert all(min((p - q).length for q in actual) < 1e-4 for p in expected_points)
        assert all(o.data.materials and o.data.materials[0].name.startswith("MatA")
                   for o in imported if o.type == "MESH")
        bpy.ops.object.delete()
        owner.select_set(True)
        ctx.view_layer.objects.active = owner
    # The actual Array shipped with Blender 5.3 is a GN asset with its
    # own Realize Instances switch. Also exercise nested prototype sets.
    essentials = Path(bpy.utils.resource_path("LOCAL")) / "datafiles/assets/nodes/geometry_nodes_essentials.blend"
    with bpy.data.libraries.load(str(essentials)) as (_, blocks):
        blocks.node_groups = ["Array"]
    ref.modifiers.clear()
    array = ref.modifiers.new("Array", "NODES")
    array.node_group = blocks.node_groups[0]
    inputs = array.properties.inputs
    inputs.Socket_5.value = 2
    inputs.Socket_8.value = (0, 0, 1)
    inputs.Socket_21.value = (0, 0, 1)
    for realize_inner, combine, relative in product((False, True), repeat=3):
        inputs.Socket_38.value = realize_inner
        info.transform_space = "RELATIVE" if relative else "ORIGINAL"
        ref.update_tag()
        link(instancer.outputs[0], realize.inputs[0])
        link(realize.outputs[0], output.inputs[0])
        ctx.view_layer.update()
        result = owner.evaluated_get(ctx.evaluated_depsgraph_get())
        expected = [owner.matrix_world @ v.co for v in result.data.vertices]
        assert len(expected) == 128
        link(instancer.outputs[0], output.inputs[0])
        act.export_combine_instances = combine
        run()
        assert counts(path) == ((1 if combine else (8 if realize_inner else 16)), 1)
        bpy.ops.object.select_all(action="DESELECT")
        bpy.ops.wm.fbx_import(filepath=str(path))
        actual = [o.matrix_world @ v.co for o in ctx.selected_objects if o.type == "MESH" for v in o.data.vertices]
        assert len(actual) == 128
        assert all(min((p - q).length for q in actual) < 1e-4 for p in expected)
        bpy.ops.object.delete()
        owner.select_set(True)
        ctx.view_layer.objects.active = owner
    primitive = node("GeometryNodeMeshCube")
    link(primitive.outputs["Mesh"], instancer.inputs["Instance"])
    act.export_combine_instances = False
    run()
    assert counts(path) == (8, 1)
print("ACT instance settings, round trips and isolated cleanup passed")
