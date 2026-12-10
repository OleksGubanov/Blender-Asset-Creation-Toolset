"""Static regression tests for Finder preferences wiring (no Blender required)."""
import ast
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1] / "act_2025_2_1"
PANEL = "VIEW3D_PT_act_data_block_finder_panel"


class FinderPreferencesTests(unittest.TestCase):
    def test_registration_order_and_defaults(self):
        tree = ast.parse((ROOT / "common/preferences.py").read_text(encoding="utf-8"))
        assignment = next(node for node in tree.body if isinstance(node, ast.Assign)
                          and any(isinstance(target, ast.Name) and target.id == "PANELS_TO_UPDATE"
                                  for target in node.targets))
        mapping = ast.literal_eval(assignment.value)
        self.assertEqual(list(mapping)[-1], PANEL)
        self.assertEqual(mapping[PANEL], "data_block_finder_panel_category")
        defaults = json.loads((ROOT / "common/default_prefs.json").read_text(encoding="utf-8"))
        self.assertIs(defaults["data_block_finder_enable"], True)
        self.assertEqual(defaults["data_block_finder_panel_category"], "ACT")

    def test_panel_registration_and_visibility(self):
        tree = ast.parse((ROOT / "other/data_block_users.py").read_text(encoding="utf-8"))
        panel = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == PANEL)
        methods = {node.name for node in panel.body if isinstance(node, ast.FunctionDef)}
        self.assertIn("poll", methods)
        order = next(node for node in panel.body if isinstance(node, ast.Assign)
                     and any(isinstance(target, ast.Name) and target.id == "bl_order"
                             for target in node.targets))
        self.assertGreater(ast.literal_eval(order.value), 0)
        classes = next(node for node in tree.body if isinstance(node, ast.Assign)
                       and any(isinstance(target, ast.Name) and target.id == "classes"
                               for target in node.targets))
        self.assertEqual(classes.value.elts[-1].id, PANEL)
        source = (ROOT / "other/data_block_users.py").read_text(encoding="utf-8")
        self.assertIn("addon.preferences.data_block_finder_enable", source)
        self.assertIn("region.active_panel_category = category", source)


if __name__ == "__main__":
    unittest.main()
