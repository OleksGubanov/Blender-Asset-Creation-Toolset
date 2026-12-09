# SPDX-License-Identifier: GPL-3.0-or-later
"""Experimental FBX workaround for material loss on collection instances."""
from collections import defaultdict, Counter
from contextlib import contextmanager
from pathlib import Path


def visible(settings):
    return (settings.export_format == "FBX" and settings.export_mode == "COLLECTION"
            and settings.export_target_engine == "UNITY")


def available(settings):
    return (visible(settings) and not settings.export_combine_meshes
            and not settings.delete_mats_before_export
            and not settings.triangulate_before_export
            and not settings.apply_rot and not settings.apply_scale)


def enabled(settings):
    return available(settings) and settings.fbx_realize_collection_instances


def collection_roots(objects):
    return [obj for obj in objects if obj.type == "EMPTY"
            and obj.instance_type == "COLLECTION" and obj.instance_collection is not None]


def material_names(materials):
    # Stock FBX omits empty slots and combines repeated material connections.
    return tuple(dict.fromkeys(mat.name for mat in materials if mat is not None))


def validate_static(obj):
    if obj.animation_data is not None or len(obj.constraints):
        raise RuntimeError(f"Collection instance test: animation/constraints not supported on {obj.name}")


def snapshot(context, roots):
    """Copy transient depsgraph instance data before any scene mutation."""
    root_set = set(roots)
    for root in roots:
        validate_static(root)
        if root.library is not None and root.override_library is None:
            raise RuntimeError(f"Collection instance test: non-editable instancer {root.name}")
        if any(obj.is_instancer for obj in root.instance_collection.all_objects):
            raise RuntimeError(f"Collection instance test: nested instancers not supported in {root.name}")
    plans = []
    for item in context.evaluated_depsgraph_get().object_instances:
        if not item.is_instance or item.parent is None:
            continue
        parent = item.parent.original
        if parent not in root_set:
            continue
        source = item.instance_object.original
        if source.type not in {"MESH", "EMPTY"} or source.is_instancer:
            raise RuntimeError(f"Collection instance test: unsupported source {source.name}")
        validate_static(source)
        if source.type == "MESH" and (len(source.modifiers) or source.data.shape_keys):
            raise RuntimeError(f"Collection instance test: use a finished static mesh ({source.name})")
        plans.append((parent, source, item.matrix_world.copy(),
                      tuple(slot.material for slot in source.material_slots)))
    counts = Counter(parent for parent, _, _, _ in plans)
    if any(not counts[root] for root in roots):
        raise RuntimeError("Collection instance test: selected instance has no evaluated objects")
    return plans


def matrix_matches(a, b, tolerance=1e-4):
    return all(abs(a[i][j] - b[i][j]) <= tolerance for i in range(4) for j in range(4))


@contextmanager
def temporary_linked_objects(context, roots, groups):
    """Keep root names and world transforms; realize children only during export.

    Source Mesh data is shared, never edited. Object-linked slots force the
    native exporter to write each material-bearing copy independently. The
    existing Preserve Shared Meshes pass can then safely merge compatible
    geometry using the explicit source Mesh identity of each temporary object.
    """
    import bpy
    from mathutils import Matrix

    context.view_layer.update()
    plans = snapshot(context, roots)
    selected = tuple(context.selected_objects)
    active = context.view_layer.objects.active
    saved = [(r, r.instance_collection, r.matrix_world.copy()) for r in roots]
    inverse = {r: world.inverted() for r, _, world in saved}
    expanded_groups = None if groups is None else dict(groups)
    expected = {}
    copies = []
    temp_collection = None
    try:
        temp_collection = bpy.data.collections.new("ACT temporary collection instances")
        context.scene.collection.children.link(temp_collection)
        for root, _, _ in saved:
            root.instance_type = "NONE"
        for parent, source, world, materials in plans:
            obj = source.copy()
            copies.append((obj, world))
            temp_collection.objects.link(obj)
            obj.parent = parent
            obj.parent_type = "OBJECT"
            obj.matrix_parent_inverse = Matrix.Identity(4)
            obj.delta_location = (0.0, 0.0, 0.0)
            obj.delta_rotation_euler = (0.0, 0.0, 0.0)
            obj.delta_rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
            obj.delta_scale = (1.0, 1.0, 1.0)
            obj.matrix_basis = inverse[parent] @ world
            obj.hide_viewport = False
            obj.hide_select = False
            obj.hide_set(False)
            if obj.type == "MESH":
                if obj.data != source.data or len(obj.material_slots) != len(materials):
                    raise RuntimeError(f"Collection instance test: copy mismatch for {source.name}")
                for slot, material in zip(obj.material_slots, materials):
                    slot.link = "OBJECT"
                    slot.material = material
                if tuple(s.material for s in source.material_slots) != materials:
                    raise RuntimeError(f"Collection instance test: source material changed on {source.name}")
                if tuple(s.material for s in obj.material_slots) != materials:
                    raise RuntimeError(f"Collection instance test: material assignment failed on {obj.name}")
                expected[obj.name] = material_names(materials)
                if expanded_groups is not None:
                    expanded_groups[obj.name] = (source.data.as_pointer(), source.data.name)
            obj.select_set(True)
        context.view_layer.update()
        for root, _, world in saved:
            if not matrix_matches(root.matrix_world, world):
                raise RuntimeError(f"Collection instance test: root transform changed for {root.name}")
        for obj, world in copies:
            if not matrix_matches(obj.matrix_world, world) or not obj.select_get():
                raise RuntimeError(f"Collection instance test: world transform/selection mismatch for {obj.name}")
        print("[ACT Collection Instances] realized:", len(copies), "mesh objects:", len(expected))
        yield expanded_groups, expected
    finally:
        # Try every cleanup step, even if another step fails.
        errors = []
        for obj, _ in reversed(copies):
            try:
                bpy.data.objects.remove(obj, do_unlink=True)
            except Exception as exc:
                errors.append(str(exc))
        for root, collection, _ in saved:
            try:
                root.instance_type = "COLLECTION"
                root.instance_collection = collection
            except Exception as exc:
                errors.append(str(exc))
        if temp_collection is not None:
            try:
                bpy.data.collections.remove(temp_collection)
            except Exception as exc:
                errors.append(str(exc))
        try:
            context.view_layer.update()
            for obj in list(context.selected_objects):
                if obj not in selected:
                    obj.select_set(False)
            for obj in selected:
                obj.select_set(True)
            context.view_layer.objects.active = active
            context.view_layer.update()
        except Exception as exc:
            errors.append(str(exc))
        if errors:
            raise RuntimeError("Collection instance test cleanup: " + "; ".join(errors))


def audit_document(doc, expected=None):
    """Read only Model/Geometry/Material connections; never infer assignments."""
    objects = {}
    models = {}
    geometries = set()
    materials = {}
    for record in doc.root(b"Objects").children:
        values = record.values()
        uid, name, kind = values[:3]
        name = name.split(b"\x00\x01", 1)[0].decode("utf-8")
        objects[uid] = record.name
        if record.name == b"Model" and kind == b"Mesh":
            models[uid] = name
        elif record.name == b"Geometry" and kind == b"Mesh":
            geometries.add(uid)
        elif record.name == b"Material":
            materials[uid] = name
    geo_links, mat_links = defaultdict(list), defaultdict(list)
    for record in doc.root(b"Connections").children:
        values = record.values()
        if len(values) != 3 or values[0] != b"OO":
            continue
        _, source, target = values
        if target not in models:
            continue
        if source in geometries:
            geo_links[target].append(source)
        elif source in materials:
            mat_links[target].append(materials[source])
    matches = {mid: name for mid, name in models.items()
               if (name in expected if expected is not None else "|Dupli|" in name)}
    actual_names = set(matches.values())
    missing = [name for mid, name in matches.items() if not mat_links[mid]]
    invalid_geometry = [name for mid, name in matches.items() if len(geo_links[mid]) != 1]
    mismatches = []
    if expected is not None:
        for mid, name in matches.items():
            if tuple(mat_links[mid]) != tuple(expected[name]):
                mismatches.append((name, expected[name], tuple(mat_links[mid])))
    return {
        "mesh_models": len(matches),
        "unique_geometry": len({gid for mid in matches for gid in geo_links[mid]}),
        "material_assignments": dict(Counter(m for mid in matches for m in mat_links[mid])),
        "without_material_links": missing,
        "invalid_geometry_links": invalid_geometry,
        "missing_models": sorted(set(expected) - actual_names) if expected is not None else [],
        "material_mismatches": mismatches,
    }


def audit_file(filepath, label, expected=None):
    """Diagnostics are best-effort and cannot change or invalidate the export."""
    try:
        from .fbx_shared_meshes import Document
        result = audit_document(Document.read(Path(filepath).read_bytes()), expected)
        print("[ACT Collection Instance Audit]", label, result)
    except Exception as exc:
        print("[ACT Collection Instance Audit] unavailable:", exc)
