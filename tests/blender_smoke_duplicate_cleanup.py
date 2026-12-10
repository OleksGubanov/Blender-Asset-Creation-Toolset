"""Blender background regression for file-wide cleanup.

Run from the repository with:
blender -b --factory-startup --python-exit-code 1 --python tests/blender_smoke_duplicate_cleanup.py
"""
import importlib.util
from pathlib import Path
import sys
import types

import bpy

# Load only the shared modules, not the complete ACT add-on.
common = Path(__file__).resolve().parents[1] / "act_2025_2_1/common"
pkg = types.ModuleType("act_cleanup_test")
pkg.__path__ = [str(common)]
sys.modules[pkg.__name__] = pkg
for name in ("duplicate_verifier", "duplicate_cleanup"):
    qualified = f"{pkg.__name__}.{name}"
    spec = importlib.util.spec_from_file_location(qualified, common / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[qualified] = module
    spec.loader.exec_module(module)
    setattr(pkg, name, module)

cleanup = pkg.duplicate_cleanup


class Reporter:
    def report(self, levels, message):
        assert "WARNING" not in levels, message
        print(message)


def run(kind, verify=False, keep=True, **kwargs):
    assert cleanup.run_cleanup(Reporter(), bpy.context, kind, verify, keep, **kwargs) == {"FINISHED"}


# A duplicate used by a hidden object in another scene must be found without selection.
first = bpy.data.materials.new("ACT_GlobalMat.002")
duplicate = bpy.data.materials.new("ACT_GlobalMat.007")
duplicate_name = duplicate.name
mesh = bpy.data.meshes.new("ACT_HiddenMesh")
obj = bpy.data.objects.new("ACT_HiddenObject", mesh)
other_scene = bpy.data.scenes.new("ACT_OtherScene")
other_scene.collection.objects.link(obj)
mesh.materials.append(duplicate)
obj.hide_render = True
bpy.ops.object.select_all(action="DESELECT")
run("materials")
assert first.name == "ACT_GlobalMat"
assert mesh.materials[0] == first
assert bpy.data.materials.get(duplicate_name) is None

# Verified mode must retain a numbered material with different content.
base = bpy.data.materials.new("ACT_VerifyMat")
base.use_nodes = True
changed = base.copy()
changed.diffuse_color = (0.23, 0.12, 0.45, 1.0)
changed_name = changed.name
run("materials", verify=True)
assert bpy.data.materials.get(changed_name) == changed

# Shader groups in materials (no geometry modifier) must be remapped.
shader = bpy.data.node_groups.new("ACT_Shader.003", "ShaderNodeTree")
shader.interface.new_socket(name="Value", in_out="INPUT", socket_type="NodeSocketFloat")
shader.interface.new_socket(name="Value", in_out="OUTPUT", socket_type="NodeSocketFloat")
source = shader.nodes.new("NodeGroupInput")
target = shader.nodes.new("NodeGroupOutput")
shader.links.new(source.outputs["Value"], target.inputs["Value"])
shader_dup = shader.copy()
shader_dup.name = "ACT_Shader.005"
shader_dup_name = shader_dup.name
mat = bpy.data.materials.new("ACT_ShaderOwner")
mat.use_nodes = True
node = mat.node_tree.nodes.new("ShaderNodeGroup")
node.node_tree = shader_dup
node.inputs["Value"].default_value = 0.37
math_node = mat.node_tree.nodes.new("ShaderNodeMath")
mat.node_tree.links.new(node.outputs["Value"], math_node.inputs[0])

# Nested geometry groups like "Merge by Distance" are also included.
geo = bpy.data.node_groups.new("ACT_Nested.003", "GeometryNodeTree")
geo.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
geo.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
source = geo.nodes.new("NodeGroupInput")
target = geo.nodes.new("NodeGroupOutput")
geo.links.new(source.outputs["Geometry"], target.inputs["Geometry"])
geo_dup = geo.copy()
geo_dup.name = "ACT_Nested.005"
geo_dup_name = geo_dup.name
parent = bpy.data.node_groups.new("ACT_Parent", "GeometryNodeTree")
nested = parent.nodes.new("GeometryNodeGroup")
nested.node_tree = geo_dup
protected = geo.copy()
protected.name = "ACT_Nested.008"
protected.use_fake_user = True
protected_name = protected.name

run("node_groups")
assert shader.name == "ACT_Shader"
assert node.node_tree == shader
assert abs(node.inputs["Value"].default_value - 0.37) < 1e-6
assert any(link.from_node == node and link.to_node == math_node for link in mat.node_tree.links)
assert bpy.data.node_groups.get(shader_dup_name) is None
assert geo.name == "ACT_Nested"
assert nested.node_tree == geo
assert bpy.data.node_groups.get(geo_dup_name) is None
assert bpy.data.node_groups.get(protected_name) == protected

# Explicit opt-out allows cleanup of a fake-user duplicate.
run("node_groups", keep=False)
assert bpy.data.node_groups.get(protected_name) is None

print("ACT file-wide duplicate cleanup smoke tests passed")

# Selected-only: shared duplicates are relinked on selected object slots,
# but the source and the unselected object's references remain intact.
original = bpy.data.materials.new("ACT_SelectedMat")
dup = bpy.data.materials.new("ACT_SelectedMat.001")
dup_name = dup.name
objects = []
for suffix in ("Selected", "Unselected"):
    mesh = bpy.data.meshes.new("ACT_" + suffix + "_Mesh")
    obj = bpy.data.objects.new("ACT_" + suffix, mesh)
    bpy.context.scene.collection.objects.link(obj)
    mesh.materials.append(dup)
    objects.append(obj)
bpy.context.view_layer.update()
bpy.ops.object.select_all(action="DESELECT")
objects[0].select_set(True)
bpy.context.view_layer.objects.active = objects[0]
run("materials", only_selected=True)
assert objects[0].data.materials[0] == original
assert objects[1].data.materials[0] == dup
assert bpy.data.materials.get(dup_name) == dup

# An unselected object sharing the same mesh must not be changed.
shared_original = bpy.data.materials.new("ACT_SharedMat")
shared_dup = bpy.data.materials.new("ACT_SharedMat.002")
mesh = bpy.data.meshes.new("ACT_SharedMesh")
mesh.materials.append(shared_dup)
for suffix in ("A", "B"):
    obj = bpy.data.objects.new("ACT_Shared_" + suffix, mesh)
    bpy.context.scene.collection.objects.link(obj)
bpy.context.view_layer.update()
bpy.ops.object.select_all(action="DESELECT")
bpy.data.objects["ACT_Shared_A"].select_set(True)
run("materials", only_selected=True)
assert mesh.materials[0] == shared_dup

# Lowest numbered original used outside the selection is not renamed.
low = bpy.data.materials.new("ACT_Numbered.002")
high = bpy.data.materials.new("ACT_Numbered.005")
objects[0].data.materials[0] = high
objects[1].data.materials[0] = low
bpy.ops.object.select_all(action="DESELECT")
objects[0].select_set(True)
run("materials", only_selected=True)
assert low.name == "ACT_Numbered.002"
assert objects[0].data.materials[0] == low
assert objects[1].data.materials[0] == low

# Shader groups reachable through a selected-only material are in scope.
shader_base = bpy.data.node_groups.new("ACT_SelectedShader", "ShaderNodeTree")
shader_base.interface.new_socket(name="Value", in_out="INPUT", socket_type="NodeSocketFloat")
shader_dup = shader_base.copy()
shader_dup.name = "ACT_SelectedShader.001"
mat = bpy.data.materials.new("ACT_SelectedShaderMat")
mat.use_nodes = True
node = mat.node_tree.nodes.new("ShaderNodeGroup")
node.node_tree = shader_dup
objects[0].data.materials[0] = mat
run("node_groups", only_selected=True)
assert node.node_tree == shader_base
print("ACT selected-only duplicate cleanup smoke tests passed")
