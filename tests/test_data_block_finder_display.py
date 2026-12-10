"""Pure Python tests for cached Finder filtering and redraw boundaries."""
import ast
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "act_2025_2_1/other/data_block_users.py"
TREE = ast.parse(SOURCE.read_text(encoding="utf-8"))
FUNCTIONS = {"_search_text", "_filter_indexed_rows"}
module = ast.Module(body=[node for node in TREE.body if isinstance(node, ast.FunctionDef)
                          and node.name in FUNCTIONS], type_ignores=[])
env = {}
exec(compile(module, str(SOURCE), "exec"), env)
filter_rows = env["_filter_indexed_rows"]


def row(key, name, object=False, direct=False, location=False, scenes=()):
    return dict(key=key, name=name, object=object, direct=direct, location=location,
                scenes=scenes, kind="Object" if object else "Mesh",
                status="Visible", library="", collections=["Walls"], flags=[])


class FinderDisplayTests(unittest.TestCase):
    def setUp(self):
        self.a = row("a", "Wall A", object=True, scenes=[("s1", "Scene 1")])
        self.b = row("b", "Wall B", object=True, scenes=[("s2", "Scene 2")])
        self.mesh = row("m", "Mesh", direct=True)
        self.place = row("c", "Collection", location=True)
        self.index = tuple((r, env["_search_text"](r)) for r in
                           [self.a, self.b, self.mesh, self.place])

    def run_filter(self, view="OBJECTS", scope="FILE", scene="", selected=(), query=""):
        return filter_rows(self.index, view, scope, scene, set(selected), query)

    def test_views_and_object_actions(self):
        self.assertEqual(self.run_filter(), ((self.a, self.b), (self.a, self.b)))
        self.assertEqual(self.run_filter("DIRECT"), ((self.mesh,), (self.a, self.b)))
        self.assertEqual(self.run_filter("LOCATIONS"), ((self.place,), (self.a, self.b)))

    def test_scope_and_query(self):
        self.assertEqual(self.run_filter(scope="SCENE", scene="s2"), ((self.b,), (self.b,)))
        self.assertEqual(self.run_filter(scope="SELECTED", selected=["a"]), ((self.a,), (self.a,)))
        self.assertEqual(self.run_filter(query="WALL B"), ((self.b,), (self.b,)))
        self.assertEqual(self.run_filter(query="not found"), ((), ()))

    def test_draw_never_filters_or_scans(self):
        panel = next(n for n in TREE.body if isinstance(n, ast.ClassDef)
                     and n.name == "VIEW3D_PT_act_data_block_finder_panel")
        for method in panel.body:
            if not isinstance(method, ast.FunctionDef) or method.name not in {"draw", "draw_content"}:
                continue
            names = {n.func.id for n in ast.walk(method) if isinstance(n, ast.Call)
                     and isinstance(n.func, ast.Name)}
            self.assertFalse(names & {"_filter_indexed_rows", "_rebuild_display",
                                       "_fill_page", "_selected_keys", "_set_result"})
        ui_list = next(n for n in TREE.body if isinstance(n, ast.ClassDef)
                       and n.name == "ACT_UL_data_users")
        self.assertFalse(any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                             and n.func.id == "_button" for n in ast.walk(ui_list)))


if __name__ == "__main__":
    unittest.main()
