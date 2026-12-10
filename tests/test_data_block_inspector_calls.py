"""Check the RNA pointer helper call signature without requiring Blender."""
import ast
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "act_2025_2_1/common/data_block_inspector.py"


class PointerCallTests(unittest.TestCase):
    def test_all_calls_pass_add_callback(self):
        tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
        calls = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "_pointer_edges"
        ]
        self.assertGreaterEqual(len(calls), 3)
        for node in calls:
            with self.subTest(line=node.lineno):
                self.assertEqual(len(node.args), 4)
                self.assertIsInstance(node.args[-1], ast.Name)
                self.assertEqual(node.args[-1].id, "add")


if __name__ == "__main__":
    unittest.main()
