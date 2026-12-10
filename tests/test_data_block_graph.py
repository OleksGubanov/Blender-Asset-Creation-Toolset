"""Pure Python tests: python tests/test_data_block_graph.py"""
import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / "act_2025_2_1/common/data_block_graph.py"
spec = importlib.util.spec_from_file_location("data_block_graph", path)
graph = importlib.util.module_from_spec(spec)
spec.loader.exec_module(graph)


class GraphTests(unittest.TestCase):
    def test_shared_mesh(self):
        paths = graph.walk_users({"Mesh": {"A", "B"}}, ["Mesh"])
        self.assertEqual(graph.union_users(paths), {"A", "B"})

    def test_nested_cycle_and_multi_root(self):
        edges = {"Image": {"Child"}, "Child": {"Parent"},
                 "Parent": {"Child", "Mat"}, "Mat": {"Mesh", "B"},
                 "Mesh": {"A", "B"}, "A": {"Collection"}, "B": {"Collection"},
                 "Collection": {"Scene", "Instance"}, "Scene": {"Unrelated"}}
        paths = graph.walk_users(edges, ["Image", "Mat", "Image"],
                                 terminal=lambda item: item == "Scene", sort_key=str)
        self.assertEqual(len(paths), 2)
        self.assertNotIn("Unrelated", graph.union_users(paths))
        self.assertEqual(graph.path_to(paths["Image"], "A"),
                         ("Image", "Child", "Parent", "Mat", "Mesh", "A"))
        self.assertIn("Instance", graph.union_users(paths))
        self.assertEqual(graph.path_to(paths["Image"], "B"),
                         ("Image", "Child", "Parent", "Mat", "B"))

    def test_orphan_and_unreachable(self):
        paths = graph.walk_users({}, ["Orphan"])
        self.assertEqual(graph.union_users(paths), set())
        self.assertEqual(graph.path_to(paths["Orphan"], "missing"), ())
        self.assertEqual(graph.path_to(paths["Orphan"], "Orphan"), ("Orphan",))

    def test_large_graph_without_recursion(self):
        edges = {i: {i + 1} for i in range(2000)}
        edges[2000] = {0}
        paths = graph.walk_users(edges, [0])
        self.assertEqual(len(graph.union_users(paths)), 2000)
        self.assertEqual(len(graph.path_to(paths[0], 2000)), 2001)


if __name__ == "__main__":
    unittest.main()
