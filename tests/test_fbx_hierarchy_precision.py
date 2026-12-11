# SPDX-License-Identifier: GPL-3.0-or-later
"""Pure NumPy regression tests; no Blender or Unity runtime is exercised."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
import numpy as np

ROOT = Path(__file__).resolve().parents[1] / "act_2025_2_1/import_export/act_fbx"


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


static_fbx_matrix = load("hierarchy_precision").static_fbx_matrix
clean_local_trs = load("clean_transforms").clean_local_trs
C = np.array([[1.,0.,0.,0.],[0.,0.,1.,0.],[0.,-1.,0.,0.],[0.,0.,0.,1.]])
I = np.eye(4, dtype=np.float32)


def transform(x=0., y=0., z=0., angle=0., scale=(1., 1., 1.)):
    m = I.copy()
    c, s = np.cos(angle), np.sin(angle)
    m[:3,:3] = np.array([[c,-s,0.],[s,c,0.],[0.,0.,1.]]) @ np.diag(scale)
    m[:3,3] = x,y,z
    return m


class Node:
    type = 'MESH'
    parented_to_armature = False
    is_object = True
    is_dupli = False

    def __init__(self, basis, parent=None, parent_inverse=None):
        self.parent = parent
        inv = I.copy() if parent_inverse is None else parent_inverse
        self.bdata = SimpleNamespace(parent_type='OBJECT', constraints=[], animation_data=None,
                                     matrix_parent_inverse=inv, matrix_basis=basis)
        local = inv @ basis
        self.matrix_global = local if parent is None else parent.matrix_global @ local

    def has_valid_parent(self, objects):
        return self.parent in objects

    def use_bake_space_transform(self, scene_data):
        return True


def scene(nodes):
    return SimpleNamespace(objects=set(nodes), settings=SimpleNamespace(global_matrix=C, global_matrix_inv=C.T))


class HierarchyPrecisionTests(unittest.TestCase):
    def test_large_parent_cancellation(self):
        root = Node(transform(150., 99., 200.))
        child = Node(transform(.14964, .035, .03), root)
        m, source = static_fbx_matrix(child, scene([root, child]))
        self.assertEqual(source, 'parent-inverse-basis64')
        np.testing.assert_allclose(m[:3,3], [.14964, .03, -.035], atol=1e-8)
        self.assertGreater(abs((np.linalg.inv(root.matrix_global) @ child.matrix_global)[2,3] - .03), 1e-6)
        self.assertEqual(clean_local_trs(m[:3,3], (0,0,0), (1,1,1), 100)[0][1:], (.03,-.035))

    def test_depths_with_rotated_scaled_parents(self):
        nodes = [Node(transform(150., -100., 50., .4, (1.5, .8, 2.)))]
        for i in range(1, 11):
            nodes.append(Node(transform(.03, .035, 2.47, .07*i), nodes[-1]))
        data = scene(nodes)
        for node in nodes[1:]:
            matrix, source = static_fbx_matrix(node, data)
            self.assertEqual(source, 'parent-inverse-basis64')
            np.testing.assert_allclose(matrix, C @ node.bdata.matrix_basis.astype(float) @ C.T, atol=1e-12)

    def test_parent_inverse_not_identity(self):
        root = Node(transform(150., -100., 50., .4))
        inv = transform(1., .5, -.25, .2)
        basis = transform(.03, .035, 2.47, -.1)
        child = Node(basis, root, inv)
        local, source = static_fbx_matrix(child, scene([root, child]))
        self.assertEqual(source, 'parent-inverse-basis64')
        np.testing.assert_allclose(local, C @ inv.astype(float) @ basis.astype(float) @ C.T, atol=1e-12)

    def test_partial_selection(self):
        root = Node(transform(10., 1., 2.))
        child = Node(transform(.03, .035, 2.47), root)
        m, source = static_fbx_matrix(child, scene([child]))
        self.assertEqual(source, 'root-world64')
        np.testing.assert_allclose(m, C @ child.matrix_global.astype(float) @ C.T)

    def test_world_mismatch_falls_back(self):
        root = Node(transform(1., 2., 3.))
        child = Node(transform(.03, .035, 2.47), root)
        child.matrix_global[0,3] += .02
        self.assertEqual(static_fbx_matrix(child, scene([root, child])), (None, 'native-world-mismatch'))

    def test_instance_matrix(self):
        root = Node(transform(10., 2., 3., .5))
        child = Node(transform(.03, .035, 2.47), root)
        child.is_object = False
        child.is_dupli = True
        m, source = static_fbx_matrix(child, scene([root, child]))
        self.assertEqual(source, 'instance-world64')
        np.testing.assert_allclose(m, C @ np.linalg.solve(root.matrix_global.astype(float), child.matrix_global.astype(float)) @ C.T)

    def test_singular_instance_fallback(self):
        root = Node(transform(scale=(0.,1.,1.)))
        child = Node(transform(.03, .035, 2.47), root)
        child.is_object = False
        child.is_dupli = True
        self.assertEqual(static_fbx_matrix(child, scene([root, child])), (None, 'native-matrix-error'))

    def test_off_grid_preserved(self):
        root = Node(transform(150., 99., 200.))
        child = Node(transform(.1496429, .035, 1.094372), root)
        m, _ = static_fbx_matrix(child, scene([root, child]))
        result = clean_local_trs(m[:3,3], (0,0,0), (1,1,1), 100)[0]
        self.assertEqual(result[0], float(child.bdata.matrix_basis[0,3]))
        self.assertEqual(result[1], float(child.bdata.matrix_basis[2,3]))
        self.assertEqual(result[2], -.035)


if __name__ == '__main__':
    unittest.main()
