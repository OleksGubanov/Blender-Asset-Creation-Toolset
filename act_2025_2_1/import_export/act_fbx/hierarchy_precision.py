# SPDX-License-Identifier: GPL-3.0-or-later
"""Recover static local transforms without subtracting rounded world positions."""
import numpy as np


def _matrix64(matrix):
    return np.asarray(matrix, dtype=np.float64)


def local_from_channels(parent_world, object_world, parent_inverse, basis):
    """Return P_inv @ basis if it reproduces the evaluated world matrix.

    Blender's stored matrices are float32. Compose their factors in float64;
    compare in world space with a float32 multiplication error bound, instead
    of obtaining the child translation by subtracting two large positions.
    """
    parent_world = _matrix64(parent_world)
    object_world = _matrix64(object_world)
    local = _matrix64(parent_inverse) @ _matrix64(basis)
    predicted = parent_world @ local
    magnitude = np.abs(parent_world) @ np.abs(local)
    tolerance = np.maximum(1e-7, 8 * np.finfo(np.float32).eps * magnitude)
    if not np.isfinite(local).all() or not np.isfinite(predicted).all():
        return None
    if not np.all(np.abs(predicted - object_world) <= tolerance):
        return None
    return local


def static_fbx_matrix(ob, scene_data):
    """Return (float64 FBX local matrix or None, source description).

    Only for the opt-in static Mesh/Empty export. Follow the same exported
    parent graph and basis corrections as ObjectWrapper.fbx_object_matrix.
    A missing exported parent makes the object a root.
    """
    settings = scene_data.settings
    if ob.parented_to_armature or ob.type not in {"MESH", "EMPTY"}:
        return None, "native"
    parent = ob.parent
    try:
        if ob.is_dupli:
            if parent is None or parent not in scene_data.objects:
                return None, "native-instance"
            # The FBX writer parents evaluated instances to their instancer.
            # Do not substitute their source Object's ordinary parent matrix.
            p = _matrix64(parent.matrix_global)
            w = _matrix64(ob.matrix_global)
            local = np.linalg.solve(p, w)
            if not np.isfinite(local).all():
                return None, "native-instance"
            source = "instance-world64"
            is_root = False
        elif ob.is_object:
            is_root = not ob.has_valid_parent(scene_data.objects)
            if is_root:
                local = _matrix64(ob.matrix_global)
                source = "root-world64"
            else:
                obj = ob.bdata
                if (parent is None or obj.parent_type != "OBJECT"
                        or obj.constraints or obj.animation_data is not None
                        or getattr(obj, "rigid_body", None) is not None):
                    return None, "native"
                local = local_from_channels(
                    parent.matrix_global, ob.matrix_global,
                    obj.matrix_parent_inverse, obj.matrix_basis)
                if local is None:
                    return None, "native-world-mismatch"
                source = "parent-inverse-basis64"
        else:
            return None, "native"

        # For a baked parent, its local basis changes by C, not by a recursive
        # world-space correction. For a baked node, geometry changes by C.
        if is_root or parent.use_bake_space_transform(scene_data):
            local = _matrix64(settings.global_matrix) @ local
        if ob.use_bake_space_transform(scene_data):
            local = local @ _matrix64(settings.global_matrix_inv)
        if not np.isfinite(local).all():
            return None, "native-nonfinite"
        return local, source
    except (ValueError, TypeError, np.linalg.LinAlgError):
        return None, "native-matrix-error"
