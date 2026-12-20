"""Run with: blender -b --factory-startup --python-exit-code 1 --python tests/test_duplicate_verifier.py"""
import importlib.util
from pathlib import Path
import bpy

path = Path(__file__).resolve().parents[1] / "act_2025_2_1/common/duplicate_verifier.py"
spec = importlib.util.spec_from_file_location("duplicate_verifier", path)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def equal(a, b):
    result, reason = mod.DuplicateVerifier().compare(a, b)
    assert result, reason


def different(a, b):
    result, reason = mod.DuplicateVerifier().compare(a, b)
    assert not result, reason


assert mod.duplicate_base_name("Wall.001") == "Wall"
assert mod.duplicate_base_name("Wall.001.002") == "Wall"
assert mod.duplicate_base_name("Wall.abc") is None

mat = bpy.data.materials.new("ACT_Test_Mat")
mat.use_nodes = True
shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
# Blender 5.3 resets the Subsurface IOR socket's enabled flag on copy
# for Random Walk. Keep the conservative comparison of distinct sockets.
raw = mat.copy()
if any(a.enabled != b.enabled for a, b in zip(shader.inputs, raw.node_tree.nodes[shader.name].inputs)):
    different(mat, raw)
shader.subsurface_method = "RANDOM_WALK_SKIN"
copy = mat.copy()
equal(mat, copy)
copy.node_tree.nodes[shader.name].location.x += 100
copy.node_tree.nodes[shader.name].label = "Editor-only label"
copy.node_tree.nodes[shader.name].hide = True
copy.node_tree.nodes[shader.name].select = False
equal(mat, copy)
copy.node_tree.nodes[shader.name].inputs["Roughness"].default_value = 0.19
different(mat, copy)
copy = mat.copy()
copy.diffuse_color = (0.1, 0.2, 0.3, 1.0)
different(mat, copy)
copy = mat.copy()
copy.node_tree.links.remove(copy.node_tree.links[0])
different(mat, copy)
tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
tex.image = bpy.data.images.new("ACT_Image", 8, 8)
copy = mat.copy()
equal(mat, copy)
copy.node_tree.nodes[tex.name].color_mapping.color_ramp.elements[0].position = 0.15
different(mat, copy)
copy = mat.copy()
copy.node_tree.nodes[tex.name].image = bpy.data.images.new("ACT_Other_Image", 8, 8)
different(mat, copy)

gn = bpy.data.node_groups.new("ACT_Test_GN", "GeometryNodeTree")
gn.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
gn.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
width = gn.interface.new_socket(name="Width", in_out="INPUT", socket_type="NodeSocketFloat")
source = gn.nodes.new("NodeGroupInput")
output = gn.nodes.new("NodeGroupOutput")
gn.links.new(source.outputs["Geometry"], output.inputs["Geometry"])
copy = gn.copy()
equal(gn, copy)
copy.nodes[source.name].location.y += 100
copy.nodes[source.name].label = "Editor-only label"
copy.interface.items_tree[width.name].description = "Editor tooltip"
equal(gn, copy)
copy.interface.items_tree[width.name].default_value = 2.0
different(gn, copy)
copy = gn.copy()
copy.nodes.new("GeometryNodeJoinGeometry")
different(gn, copy)
copy = gn.copy()
copy.links.remove(copy.links[0])
different(gn, copy)
assert "default_value" in mod._first_difference((("default_value", 1.0),), (("default_value", 2.0),), "nodes")
print("ACT duplicate verifier tests passed")
