# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only helpers for native FBX collection-instance material repair."""
from collections import defaultdict, Counter
from pathlib import Path


def available(settings, effective_target=None):
    return (settings.export_format == "FBX" and settings.export_mode == "COLLECTION"
            and (effective_target if effective_target is not None else settings.export_target_engine) == "UNITY"
            and not settings.export_combine_meshes
            and not settings.delete_mats_before_export and not settings.triangulate_before_export
            and not settings.apply_rot and not settings.apply_scale)


def collection_roots(objects):
    return [obj for obj in objects if obj.type == "EMPTY"
            and obj.instance_type == "COLLECTION" and obj.instance_collection is not None]


def material_names(materials):
    # Stock FBX omits empty slots and combines repeated material connections.
    return tuple(dict.fromkeys(mat.name for mat in materials if mat is not None))


def validate_static(obj):
    if obj.animation_data is not None or len(obj.constraints):
        raise RuntimeError(f"Repair: animation/constraints not supported on {obj.name}")


def effective_evaluated_materials(source, mesh):
    """Match the native FBX exporter's evaluated mesh/Object slot precedence."""
    materials = list(mesh.materials)
    for i, slot in enumerate(source.material_slots):
        if i >= len(materials):
            break
        if slot.link == "OBJECT":
            materials[i] = slot.material
    return tuple(materials)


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
