"""Blender background smoke: blender -b --factory-startup --python-exit-code 1 --python tests/blender_smoke_data_block_users.py"""
import importlib
from pathlib import Path
import sys
import types
import bpy

common = Path(__file__).resolve().parents[1] / "act_2025_2_1/common"
pkg = types.ModuleType("act_graph_test")
pkg.__path__ = [str(common)]
sys.modules[pkg.__name__] = pkg
inspector = importlib.import_module(pkg.__name__ + ".data_block_inspector")

mesh = bpy.data.meshes.new("ACT_UsersMesh")
a = bpy.data.objects.new("ACT_UsersA", mesh)
b = bpy.data.objects.new("ACT_UsersB", mesh)
for obj in (a, b):
    bpy.context.scene.collection.objects.link(obj)
other = bpy.data.objects.new("ACT_Unrelated", bpy.data.meshes.new("ACT_OtherMesh"))
bpy.context.scene.collection.objects.link(other)
mat = bpy.data.materials.new("ACT_UsersMat")
mesh.materials.append(mat)
mat.use_nodes = True
image = bpy.data.images.new("ACT_UsersImage", 8, 8)
group = bpy.data.node_groups.new("ACT_UsersShader", "ShaderNodeTree")
node = group.nodes.new("ShaderNodeTexImage")
node.image = image
mat.node_tree.nodes.new("ShaderNodeGroup").node_tree = group
# Exercise both RNA pointer traversal call sites, including a real GN modifier.
# Separate target prevents object-to-object traversal from affecting mesh counts.
target = bpy.data.objects.new("ACT_ReferenceTarget", None)
bpy.context.scene.collection.objects.link(target)
mirror = a.modifiers.new("ACT_TestMirror", "MIRROR")
mirror.mirror_object = target
constraint = b.constraints.new("COPY_LOCATION")
constraint.name = "ACT_TestConstraint"
constraint.target = target
gn = bpy.data.node_groups.new("ACT_UsersGeometry", "GeometryNodeTree")
gn.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
gn.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
source = gn.nodes.new("NodeGroupInput")
output = gn.nodes.new("NodeGroupOutput")
gn.links.new(source.outputs["Geometry"], output.inputs["Geometry"])
modifier = a.modifiers.new("ACT_TestGeometry", "NODES")
modifier.node_group = gn

bpy.context.view_layer.update()
bpy.ops.object.select_all(action="DESELECT")
a.select_set(True)
before = set(bpy.context.selected_objects)


def names(root):
    report = inspector.inspect_users([root], bpy.context)
    return {row["name"] for row in report["rows"] if row["object"]}


assert names(mesh) == {a.name, b.name}
assert a.name in names(gn)
assert {a.name, b.name} <= names(target)
_, labels = inspector.build_graph([target, gn])
assert "Modifier: ACT_TestMirror / mirror_object" in labels[(target, a)]
assert "Constraint: ACT_TestConstraint / target" in labels[(target, b)]
assert "Modifier: ACT_TestGeometry / node_group" in labels[(gn, a)]
assert {a.name, b.name} <= names(image)
assert other.name not in names(image)
assert {a.name, b.name} <= names(group)
assert bpy.context.selected_objects and set(bpy.context.selected_objects) == before
assert inspector.resolve_keys([inspector.id_key(image)])[inspector.id_key(image)] == image
orphan = bpy.data.materials.new("ACT_UsersOrphan")
assert inspector.inspect_users([orphan], bpy.context)["object_count"] == 0
print("ACT data-block user inspector smoke tests passed")
