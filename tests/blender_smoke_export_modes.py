# SPDX-License-Identifier: GPL-3.0-or-later
"""Black-box static export, multi-file atomicity and preflight tests. Blender 5.3."""
from itertools import product
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import bpy
from mathutils import Vector

assert bpy.app.background
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.preferences.addon_enable(module="act_2025_2_1")
from act_2025_2_1.import_export import fbx_shared_meshes as fbx, fbx_collection_instances, utils

ctx = bpy.context
act = ctx.scene.act
act.custom_export_path = True
act.use_collection_instance_offset = True
act.fbx_clean_transforms = True
act.apply_rot = act.apply_scale = True
act.apply_loc = False
act.export_custom_options = True
act.export_custom_props = True
act.export_smoothing = "EDGE"
ctx.preferences.edit.use_global_undo = False
source = ctx.scene
layer = ctx.view_layer
collection = ctx.collection
collection.instance_offset = (0.25, -1.5, 2)
ctx.scene.cursor.location = (0.125, 0.25, 0.5)


def clear():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()


def cube(name, loc):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    ctx.object.name = name
    return ctx.object


def run(error=None):
    layer.update()
    def state():
        return (ctx.scene, ctx.view_layer, ctx.object, list(ctx.selected_objects),
                tuple(ctx.scene.cursor.location), ctx.scene.tool_settings.transform_pivot_point,
                tuple((o, o.data, o.parent, o.matrix_world.copy(), tuple(o.modifiers)) for o in source.objects),
                tuple((block, block.users) for seq in (bpy.data.meshes, bpy.data.objects, bpy.data.materials,
                                                      bpy.data.scenes, bpy.data.node_groups) for block in seq))
    before = state()
    try:
        result = bpy.ops.object.act_export()
    except RuntimeError as exc:
        assert error and error.lower() in str(exc).lower(), exc
    else:
        assert not error and result == {"FINISHED"}, (error, result)
    layer.update()
    assert before == state(), "Export leaked data or changed the original scene"


def points(objects, offset=Vector()):
    graph = ctx.evaluated_depsgraph_get()
    return [(obj.matrix_world @ v.co) - offset for source in objects if source.type == "MESH"
            for obj in (source.evaluated_get(graph),) for v in obj.data.vertices]


def compare(expected, actual):
    assert actual and expected
    # OBJ can split vertices at UV seams. Compare positions in both directions.
    for group, ref in ((expected, actual), (actual, expected)):
        distance = max(min((p - q).length for q in ref) for p in group)
        assert distance < 1e-4, (distance, group[:3], ref[:3])


def read_file(path):
    if path.suffix == ".fbx":
        status = bpy.ops.wm.fbx_import(filepath=str(path))
    elif path.suffix == ".obj":
        assert "__ACT" not in path.read_text(encoding="utf8")
        status = bpy.ops.wm.obj_import(filepath=str(path))
    else:
        status = bpy.ops.import_scene.gltf(filepath=str(path))
    assert "FINISHED" in status


def roundtrip(mode, join, empty, fmt, backend, target, apply_loc=False, triangulate=False):
    print("CASE", mode, join, empty, fmt, backend, target, apply_loc, triangulate, flush=True)
    clear()
    if empty:
        bpy.ops.object.empty_add(location=(3, 0, 1))
        root = ctx.object
        root.name = "Root"
    else:
        root = cube("Root", (3, 0, 1))
    stairs = cube("Stairs", (-4, -0.5, 0.5))
    stairs["identifier"] = 42
    stairs.data.materials.append(bpy.data.materials.new("Steps"))
    stairs.data.vertices[0].co.x += 0.1
    array = stairs.modifiers.new("Array", "ARRAY")
    array.count = 3
    array.relative_offset_displace = (1, 0, 1)
    mirror = stairs.modifiers.new("Mirror", "MIRROR")
    mirror.use_axis = (False, True, False)
    mirror.mirror_object = root
    second = cube("Second", (5, 0, 0))
    second.rotation_euler = (0.37, -0.4, 0.3)
    second.scale = (-1.4, 0.7, 1.5)
    if mode == "PARENT":
        root.scale = (1.1, 1.2, 0.9)
        root.rotation_euler.z = 0.31
        stairs.parent = second.parent = root
        second.matrix_parent_inverse = root.matrix_world.inverted()
        bpy.ops.object.select_all(action="DESELECT")
        root.select_set(True)
    else:
        bpy.ops.object.select_all(action="SELECT")
    layer.objects.active = root
    layer.update()
    offset = collection.instance_offset if mode == "COLLECTION" else Vector()
    if apply_loc and mode == "PARENT":
        offset = root.matrix_world.translation
    expected = points(ctx.scene.objects, offset)
    act.export_mode, act.export_format, act.fbx_backend, act.export_target_engine = mode, fmt, backend, target
    act.apply_loc = apply_loc
    act.triangulate_before_export = triangulate
    act.export_combine_meshes = join
    with TemporaryDirectory() as folder:
        act.export_path = folder
        run()
        paths = [p for p in Path(folder).iterdir() if p.suffix != ".mtl"]
        assert len(paths) == (3 if mode == "INDIVIDUAL" else 1), paths
        assert not any(p.name.startswith(".act-") for p in paths)
        clear()
        for path in paths:
            read_file(path)
        assert all("__ACT" not in o.name for o in ctx.scene.objects)
        meshes = [o for o in ctx.scene.objects if o.type == "MESH"]
        if fmt != "OBJ":
            assert len(meshes) == (1 if join and mode != "INDIVIDUAL" else 3 - int(empty)), meshes
        if triangulate:
            assert all(len(p.vertices) == 3 for o in meshes for p in o.data.polygons)
        assert any(len(o.data.uv_layers) for o in meshes)
        if not join and fmt != "OBJ":
            stairs = ctx.scene.objects.get("Stairs")
            assert stairs and stairs.get("identifier") == 42, stairs
            assert stairs.data.materials[0].name.startswith("Steps")
        if fmt == "FBX" and backend == "BLENDER" and target == "UNITY":
            # Legacy native Unity writes -Y/Z axes without space conversion.
            # Blender's FBX importer converts back using the declared axes.
            expected = [Vector((-v.x, -v.y, v.z)) for v in expected]
        compare(expected, points(meshes))


for join, empty, apply in product((False, True), repeat=3):
    roundtrip("PARENT", join, empty, "FBX", "ACT", "UNITY_PRE_ROTATED", apply)
for join, mode in product((False, True), ("ALL", "COLLECTION", "INDIVIDUAL")):
    roundtrip(mode, join, False, "FBX", "ACT", "UNITY_PRE_ROTATED")
for fmt, backend, target in (("FBX", "ACT", "UNITY"), ("FBX", "BLENDER", "UNITY_PRE_ROTATED"),
                             ("FBX", "BLENDER", "UNREAL"), ("FBX", "BLENDER", "UNITY"),
                             ("OBJ", "ACT", "UNREAL"), ("GLTF", "ACT", "UNREAL")):
    for join in (False, True):
        roundtrip("COLLECTION", join, False, fmt, backend, target, triangulate=True)

clear()
root = cube("Base", (1, 2, 3))
child = root.copy()
ctx.collection.objects.link(child)
child.name = "Other"
child.location.x = 9
child.select_set(True)
act.export_mode, act.export_format, act.fbx_backend, act.export_target_engine = "ALL", "FBX", "ACT", "UNITY"
act.triangulate_before_export = act.export_combine_meshes = False
act.fbx_preserve_shared_meshes = True
mat1 = bpy.data.materials.new("Red")
mat2 = bpy.data.materials.new("Blue")
root.data.materials.append(mat1)
child.material_slots[0].link = "OBJECT"
child.material_slots[0].material = mat2
with TemporaryDirectory() as folder:
    act.export_path = folder
    path = Path(folder) / "Base.fbx"
    def check(expect, materials=2):
        run()
        doc = fbx.Document.read(path.read_bytes())
        items = doc.root(b"Objects").children
        assert sum(n.name == b"Geometry" for n in items) == expect
        assert sum(n.name == b"Material" for n in items) == materials
        assert child.data == root.data and child.material_slots[0].material == mat2
    check(1)
    child.scale.x = 2
    check(2)
    act.apply_scale = False
    check(1)
    child.modifiers.new("Array", "ARRAY")
    check(2)
    act.delete_mats_before_export = True
    check(2, 0)
    act.delete_mats_before_export = False
    act.export_mode = "INDIVIDUAL"
    initial = path.read_bytes()
    real_export = utils.export_model
    calls = []
    def fail_second(*args, **kwargs):
        calls.append(args[1])
        if len(calls) == 2:
            raise RuntimeError("second writer failed")
        return real_export(*args, **kwargs)
    with patch.object(utils, "export_model", side_effect=fail_second):
        run("second writer failed")
    assert path.read_bytes() == initial and list(Path(folder).iterdir()) == [path]
    root.name, child.name = "Test?", "Test*"
    run("overwrite")
    act.export_mode = "ALL"
    act.use_custom_export_axes = True
    run("custom axes")
    act.fbx_backend = "BLENDER"
    act.custom_export_forward_axis = "-Y"
    act.custom_export_up_axis = "Y"
    run("different")
    act.use_custom_export_axes = False
    act.set_custom_fbx_name = True
    act.custom_fbx_name = ".."
    run("invalid export name")
    act.set_custom_fbx_name = False
    child.modifiers[0].show_render = False
    run("viewport-only")
    child.modifiers.clear()
    root.shape_key_add(name="Basis")
    act.fbx_backend = "ACT"
    run("shape keys")
    assert path.read_bytes() == initial and list(Path(folder).iterdir()) == [path]

clear()
act.export_mode, act.export_format = "COLLECTION", "FBX"
act.apply_rot = act.apply_scale = act.use_custom_export_axes = False
act.apply_loc = False
act.use_collection_instance_offset = False
act.export_target_engine = "UNITY"
library = bpy.data.collections.new("Source")
ctx.scene.collection.children.link(library)
original = cube("Piece", (3, 0, 0))
original.data.materials.append(bpy.data.materials.new("Tile"))
library.objects.link(original)
with TemporaryDirectory() as folder:
    act.export_path = folder
    run("unambiguous collection")
    collection.objects.unlink(original)
    library.instance_offset = (2, 0, 0)
    for index in range(3):
        bpy.ops.object.empty_add(location=(5 + index * 3, 0, 0))
        ctx.object.instance_collection = library
        ctx.object.instance_type = "COLLECTION"
    bpy.ops.object.select_all(action="SELECT")
    original.select_set(False)
    act.export_combine_meshes = True
    run("collection instance")
    act.export_combine_meshes = False
    for writer in ("ACT", "BLENDER"):
        act.fbx_backend = writer
        run()
        path = next(Path(folder).glob("*.fbx"))
        doc = fbx.Document.read(path.read_bytes())
        audit = fbx_collection_instances.audit_document(doc)
        assert audit["mesh_models"] == 3 and audit["unique_geometry"] == 1
        assert audit["material_assignments"] == {"Tile": 3}
        assert not audit["without_material_links"] and not audit["invalid_geometry_links"]
        assert library.users == 4

# Boolean depends on the evaluated cutter and its transforms. Neither
# triangulation nor material removal can touch the source mesh.
clear()
act.export_mode, act.export_format = "ALL", "FBX"
act.export_target_engine, act.fbx_backend = "UNITY_PRE_ROTATED", "ACT"
act.fbx_preserve_shared_meshes = False
act.apply_rot = act.apply_scale = True
cutter = cube("Cutter", (0.25, 0, 0.3))
cutter.scale = (0.3, 2, 0.75)
cutter.rotation_euler.y = 0.27
cutter.modifiers.new("Repeat", "ARRAY").relative_offset_displace = (-1.5, 0, 0)
plate = cube("Plate", (0, 0, 0))
plate.modifiers.new("Cut", "BOOLEAN").object = cutter
cutter.select_set(True)
layer.update()
expected = points(ctx.selected_objects)
assert len(expected) > 24
with TemporaryDirectory() as folder:
    act.export_path = folder
    for join in (False, True):
        act.export_combine_meshes = join
        run()
        bpy.ops.object.select_all(action="DESELECT")
        read_file(Path(folder) / "Plate.fbx")
        compare(expected, points(ctx.selected_objects))
        bpy.ops.object.delete()
        plate.select_set(True)
        cutter.select_set(True)
        layer.objects.active = plate

# Native pass-through must keep shape keys on the mesh.
clear()
act.export_combine_meshes = act.apply_rot = act.apply_scale = False
act.fbx_backend = "BLENDER"
mesh = cube("Animated", (1, 0, 0))
mesh.shape_key_add(name="Basis")
mesh.shape_key_add(name="Move").data[0].co.x += 0.1
with TemporaryDirectory() as folder:
    act.export_path = folder
    for fmt in ("FBX", "GLTF"):
        act.export_format = fmt
        run()
        path = Path(folder) / ("Animated.fbx" if fmt == "FBX" else "Animated.glb")
        bpy.ops.object.select_all(action="DESELECT")
        read_file(path)
        imported = next(o for o in ctx.selected_objects if o.type == "MESH")
        assert imported.data.shape_keys and len(imported.data.shape_keys.key_blocks) == 2
        bpy.ops.object.delete()
        mesh.select_set(True)
        layer.objects.active = mesh
print("ACT group modes, format conversions, links, materials and conflict guards passed")
