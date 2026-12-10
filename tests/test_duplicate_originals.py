"""Name-resolution regression tests; run with Python, no Blender required."""
import ast
from pathlib import Path
from types import SimpleNamespace
import re

path = Path(__file__).resolve().parents[1] / "act_2025_2_1/common/duplicate_verifier.py"
tree = ast.parse(path.read_text(encoding="utf-8"))
names = {"duplicate_base_name", "resolve_duplicate_originals"}
module = ast.Module(body=[node for node in tree.body if isinstance(node, ast.FunctionDef)
                          and node.name in names], type_ignores=[])
env = {"re": re}
exec(compile(module, str(path), "exec"), env)
resolve = env["resolve_duplicate_originals"]


def item(name, kind="GeometryNodeTree", library=None, editable=True):
    return SimpleNamespace(name=name, bl_idname=kind, library=library,
                           override_library=None, is_editable=editable)


small, large, other = item("Wall.999"), item("Wall.1000"), item("Unrelated.003")
originals, count = resolve([large, other, small], [large], "GeometryNodeTree")
assert count == 1 and originals["Wall"] is small and small.name == "Wall"
assert large.name == "Wall.1000" and other.name == "Unrelated.003"
assert resolve([large, small], [large], "GeometryNodeTree") == ({"Wall": small}, 0)
a, b = item("Mat", "Material"), item("Mat.000", "Material")
assert resolve([a, b], [b]) == ({"Mat": a}, 0)
a, b = item("Mat.003", "Material"), item("Mat.000", "Material")
assert resolve([a, b], [a]) == ({"Mat": b}, 1) and b.name == "Mat"
only = item("Solo.005")
assert resolve([only], [only], "GeometryNodeTree") == ({"Solo": only}, 1)
a, b = item("Nested.002"), item("Nested.001.005")
assert resolve([a, b], [a], "GeometryNodeTree") == ({"Nested": b}, 1)
linked, local = item("Linked.001", library="library.blend"), item("Linked.002")
assert resolve([linked, local], [local], "GeometryNodeTree") == ({"Linked": local}, 1)
assert linked.name == "Linked.001"
shader, geo = item("Occupied", "ShaderNodeTree"), item("Occupied.003")
assert resolve([shader, geo], [geo], "GeometryNodeTree") == ({}, 0)
assert geo.name == "Occupied.003"
print("ACT duplicate original resolution tests passed")
