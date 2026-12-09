# SPDX-License-Identifier: GPL-3.0-or-later
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

PATH = Path(__file__).resolve().parents[1] / 'act_2025_2_1/rename/instance_names.py'
spec = importlib.util.spec_from_file_location('instance_names', PATH)
rename = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rename)


class Object:
    def __init__(self, name, collection=None, **kwargs):
        self.name = name
        self.type = kwargs.get('type', 'EMPTY')
        self.instance_type = 'COLLECTION' if collection else 'NONE'
        self.instance_collection = NS(name=collection) if collection else None
        self.library = kwargs.get('library')
        self.override_library = kwargs.get('override_library')
        self.location = (1, 2, 3)


class InstanceNameTests(unittest.TestCase):
    def test_global_names_and_unchanged_suffixes(self):
        keep = Object('Wall_T3.007', 'Wall_T3')
        ordinary = Object('Wall_T3', type='MESH')
        hidden = Object('Wall_T1.058', 'Wall_T3')
        other = Object('Empty', 'Wall_T3')
        objects = [keep, ordinary, hidden, other]
        self.assertEqual(len(rename.sync_instance_names(objects)), 2)
        self.assertEqual((other.name, hidden.name), ('Wall_T3.001', 'Wall_T3.002'))
        self.assertEqual(keep.name, 'Wall_T3.007')
        self.assertEqual(ordinary.name, 'Wall_T3')
        self.assertEqual(hidden.location, (1, 2, 3))
        self.assertEqual(hidden.instance_collection.name, 'Wall_T3')
        self.assertEqual(rename.sync_instance_names(objects), [])

    def test_selected_scope_reserves_names_outside_selection(self):
        outside = Object('A', 'B')
        outside_suffix = Object('A.001', 'C')
        selected = Object('Wrong', 'A')
        objects = [outside, outside_suffix, selected]
        changes = rename.sync_instance_names(objects, [selected])
        self.assertEqual(len(changes), 1)
        self.assertEqual(selected.name, 'A.002')
        self.assertEqual((outside.name, outside_suffix.name), ('A', 'A.001'))
        self.assertEqual(rename.sync_instance_names(objects, [selected]), [])

    def test_empty_scope_never_falls_back_to_all(self):
        a = Object('Wrong', 'A')
        self.assertEqual(rename.sync_instance_names([a], []), [])
        self.assertEqual(a.name, 'Wrong')

    def test_scene_scope_leaves_other_scenes_untouched(self):
        a, b = Object('A', 'B'), Object('B', 'A')
        hidden = Object('Wrong', 'C')
        objects = [a, b, hidden]
        changes = rename.sync_instance_names(objects, [a, hidden])
        self.assertEqual(len(changes), 2)
        self.assertEqual((a.name, b.name, hidden.name), ('B.001', 'B', 'C'))
        self.assertEqual(rename.sync_instance_names(objects, [a, hidden]), [])

    def test_swapped_collection_names(self):
        a, b = Object('A', 'B'), Object('B', 'A')
        rename.sync_instance_names([a, b])
        self.assertEqual((a.name, b.name), ('B', 'A'))

    def test_linked_and_overrides_untouched(self):
        a = Object('A', 'Target', library=object())
        b = Object('B', 'Target', override_library=object())
        c = Object('Other', 'A')
        rename.sync_instance_names([a, b, c])
        self.assertEqual((a.name, b.name, c.name), ('A', 'B', 'A.001'))

    def test_exact_collection_names_and_regex_characters(self):
        a = Object('Module.[01].001.1000', 'Module.[01].001')
        b = Object('Wrong', 'Module.[01].001')
        rename.sync_instance_names([a, b])
        self.assertEqual(a.name, 'Module.[01].001.1000')
        self.assertEqual(b.name, 'Module.[01].001')

    def test_numbering_beyond_999(self):
        objects = [Object('A', 'A')] + [Object(f'A.{i:03d}', 'A') for i in range(1, 1000)]
        target = Object('Wrong', 'A')
        rename.sync_instance_names(objects + [target])
        self.assertEqual(target.name, 'A.1000')

    def test_failed_exact_name_restores_originals(self):
        class Limited(Object):
            @property
            def name(self):
                return self._name

            @name.setter
            def name(self, value):
                self._name = value[:63]

        a = Object('Wrong1', 'A')
        b = Limited('Wrong2', 'X' * 63)
        occupied = Object('X' * 63, type='MESH')
        with self.assertRaisesRegex(RuntimeError, 'original names restored'):
            rename.sync_instance_names([a, b, occupied])
        self.assertEqual((a.name, b.name), ('Wrong1', 'Wrong2'))
        self.assertEqual(occupied.name, 'X' * 63)


if __name__ == '__main__':
    unittest.main()
