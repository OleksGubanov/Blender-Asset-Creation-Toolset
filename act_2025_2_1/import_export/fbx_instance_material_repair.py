# SPDX-License-Identifier: GPL-3.0-or-later
"""Conservative repair of missing native FBX collection-instance material links.

No scene mutation or mesh creation. A complete donor must reference the same
source Object and exported Geometry, with the expected ordered material names.
Only wholly absent material connections are repaired; ambiguity fails closed.
"""
from collections import Counter, defaultdict
from pathlib import Path
import os
import tempfile
from time import perf_counter

from . import fbx_collection_instances as instances
from . import fbx_shared_meshes as fbx


def id_name(obj):
    # Match Blender's FBX get_bid_name for Model names, including linked IDs.
    library = getattr(obj, "library", None)
    return obj.name if library is None else f"{obj.name}_L_{library.name}"


def dupli_name(parent, source, persistent_id):
    # Match ObjectWrapper._get_dup_num_id in Blender's Python FBX exporter.
    ids = tuple(persistent_id)
    end = max((i + 1 for i, value in enumerate(ids)
               if value not in (0, 2147483647)), default=0)
    suffix = ".".join(str(value) for value in ids[:end])
    return f"{id_name(parent)}|{id_name(source)}|Dupli|{suffix}"


def expected_materials(source, depsgraph):
    if source.data.shape_keys:
        raise RuntimeError(f"Repair: Shape Keys unsupported on {source.name}")
    if any(mod.type == "ARMATURE" and (mod.show_viewport or mod.show_render)
           for mod in source.modifiers):
        raise RuntimeError(f"Repair: active Armature unsupported on {source.name}")
    if any(mod.show_viewport or mod.show_render for mod in source.modifiers):
        evaluated = source.evaluated_get(depsgraph)
        if not evaluated.is_evaluated or evaluated.type != "MESH":
            raise RuntimeError(f"Repair: cannot read evaluated materials on {source.name}")
        materials = instances.effective_evaluated_materials(source, evaluated.data)
    else:
        materials = tuple(slot.material for slot in source.material_slots)
    return canonical_material_names(materials, source.name)


def canonical_material_names(materials, source_name):
    """Collapse evaluated aliases, not distinct original Material datablocks."""
    by_name = {}
    for material in materials:
        if material is None:
            continue
        original = getattr(material, "original", None)
        if original is not None:
            material = original
        identity = material.as_pointer()
        name = material.name
        if name in by_name and by_name[name] != identity:
            raise RuntimeError(f"Repair: ambiguous material names on {source_name}: {name}")
        by_name[name] = identity
    # Blender's FBX exporter skips empty slots and repeated materials.
    return tuple(by_name)


def snapshot_plan(context, roots, groups):
    """Read evaluated instance names and source slots before native export."""
    context.view_layer.update()
    depsgraph = context.evaluated_depsgraph_get()
    root_set = set(roots)
    for root in roots:
        instances.validate_static(root)
        if any(obj.is_instancer for obj in root.instance_collection.all_objects):
            raise RuntimeError(f"Repair: nested instancers unsupported in {root.name}")
    plan = {}
    cached = {}
    counts = Counter()
    expanded = None if groups is None else dict(groups)
    for item in depsgraph.object_instances:
        if not item.is_instance or item.parent is None:
            continue
        parent = item.parent.original
        if parent not in root_set:
            continue
        source = item.instance_object.original
        counts[parent] += 1
        if source.is_instancer or source.type not in {"MESH", "EMPTY"}:
            raise RuntimeError(f"Repair: unsupported source {source.name}")
        instances.validate_static(source)
        if source.type != "MESH":
            continue
        name = dupli_name(parent, source, item.persistent_id)
        if name in plan or (expanded is not None and name in expanded):
            raise RuntimeError(f"Repair: ambiguous instance name {name}")
        if source not in cached:
            cached[source] = expected_materials(source, depsgraph)
        plan[name] = (source.as_pointer(), cached[source])
        if expanded is not None:
            expanded[name] = (source.data.as_pointer(), source.data.name)
    if any(not counts[root] for root in roots):
        raise RuntimeError("Repair: selected instance has no evaluated objects")
    if not plan:
        raise RuntimeError("Repair: selected collection instances have no meshes")
    return plan, expanded


def repair_document(doc, plan):
    """Plan and validate all changes before appending any OO connections.

    plan maps exact exported Model name to (source Object identity, ordered
    material names). Never borrow from another source, even with the same Mesh.
    """
    fbx.require(bool(plan), "Repair: empty source plan")
    by_id, models, geometries, materials = {}, {}, {}, {}
    for record in doc.root(b"Objects").children:
        values = record.values()
        fbx.require(len(values) >= 3 and isinstance(values[0], int),
                    "Repair: invalid object header")
        uid, name, kind = values[:3]
        fbx.require(uid not in by_id, "Repair: duplicate object ID")
        by_id[uid] = record.name
        if record.name == b"Model" and kind == b"Mesh":
            models[uid] = name.split(b"\x00\x01", 1)[0].decode("utf-8")
        elif record.name == b"Geometry" and kind == b"Mesh":
            geometries[uid] = record
        elif record.name == b"Material":
            materials[uid] = name.split(b"\x00\x01", 1)[0].decode("utf-8")

    matches = {mid: name for mid, name in models.items() if name in plan}
    name_counts = Counter(matches.values())
    fbx.require(set(name_counts) == set(plan) and all(n == 1 for n in name_counts.values()),
                "Repair: missing or ambiguous exported instance Models")
    # Do not silently ignore another native dupli inside this export scope.
    fbx.require(not any("|Dupli|" in name and name not in plan for name in models.values()),
                "Repair: unplanned native instance Models")
    material_name_counts = Counter(materials.values())
    connections = doc.root(b"Connections")
    geo_links, mat_links = defaultdict(list), defaultdict(list)
    for record in connections.children:
        values = record.values()
        fbx.require(record.name == b"C" and len(values) >= 3,
                    "Repair: invalid connection")
        mode, source, target = values[:3]
        if target not in matches:
            continue
        if source in geometries or source in materials:
            fbx.require(mode == b"OO" and len(values) == 3,
                        "Repair: unsupported Model connection")
            (geo_links if source in geometries else mat_links)[target].append(source)

    maxima = {}
    donors = {}
    missing = []
    already_correct = 0
    for mid, name in matches.items():
        source_id, expected = plan[name]
        fbx.require(len(geo_links[mid]) == 1, f"Repair: invalid Geometry links on {name}")
        gid = geo_links[mid][0]
        actual = tuple(mat_links[mid])
        # Reuse the existing strict FBX material layer/index validator.
        if gid not in maxima:
            _, maxima[gid] = fbx.geometry_signature(geometries[gid])
        maximum = maxima[gid]
        fbx.require((0 <= maximum < len(expected)) if expected else maximum == -1,
                    f"Repair: invalid polygon material indices on {name}")
        fbx.require(len(set(expected)) == len(expected) and
                    all(material_name_counts[n] == 1 for n in expected),
                    f"Repair: missing or ambiguous Material records on {name}")
        key = (source_id, gid, expected)
        if not actual and expected:
            missing.append((mid, name, key))
            continue
        fbx.require(len(set(actual)) == len(actual) and
                    tuple(materials[uid] for uid in actual) == expected,
                    f"Repair: partial or unexpected existing materials on {name}")
        already_correct += 1
        if actual:
            previous = donors.setdefault(key, actual)
            fbx.require(previous == actual, f"Repair: conflicting donors on {name}")

    additions = []
    for mid, name, key in missing:
        fbx.require(key in donors, f"Repair: no verified material donor for {name}")
        additions.extend(fbx.Node(b"C", 3, fbx.scalar(b"OO", uid, mid))
                         for uid in donors[key])
    # All targets checked. Existing links, Geometry, Models and Definitions stay intact.
    connections.children.extend(additions)
    return {
        "mesh_models": len(matches),
        "unique_geometry": len(maxima),
        "already_correct_models": already_correct,
        "repaired_models": len(missing),
        "added_material_links": len(additions),
    }


def repair_file(filepath, plan):
    """Atomic rewrite with verification; an unsupported file stays native."""
    started = perf_counter()
    path = Path(filepath)
    doc = fbx.Document.read(path.read_bytes())
    result = repair_document(doc, plan)
    expected = {name: mats for name, (_, mats) in plan.items()}
    audit = instances.audit_document(doc, expected)
    fbx.require(not (audit["invalid_geometry_links"] or audit["missing_models"]
                     or audit["material_mismatches"]), "Repair: final audit failed")
    if result["added_material_links"]:
        fd, temp = tempfile.mkstemp(prefix=".act-fbx-materials-", suffix=".tmp",
                                    dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                doc.write(stream)
            checked = fbx.Document.read(Path(temp).read_bytes())
            fbx.require([fbx.record_signature(n) for n in checked.roots] ==
                        [fbx.record_signature(n) for n in doc.roots],
                        "Repair: FBX rewrite verification failed")
            del checked
            os.replace(temp, path)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
    result["elapsed_seconds"] = round(perf_counter() - started, 6)
    result["file"] = str(path)
    return result


def prepare_export(context, groups, effective_target=None):
    """Snapshot only in the validated static Unity/By Collection configuration.

    Failures must not interrupt ACT's existing scene restoration path.
    A failed snapshot prevents both post-passes for that file.
    """
    if groups is None or not instances.available(context.scene.act, effective_target=effective_target):
        return groups, None, None
    try:
        roots = instances.collection_roots(context.selected_objects)
        if not roots:
            return groups, None, None
        plan, expanded = snapshot_plan(context, roots, groups)
        return expanded, plan, None
    except Exception as exc:
        return groups, None, str(exc)


def postprocess_file(filepath, groups, plan=None, preparation_error=None):
    """Repair first, then run unchanged strict geometry deduplication.

    The caller must have completed native export successfully. A failed repair
    leaves the native file intact, emits a warning report and skips deduplication.
    An optimization failure after repair retains the already repaired file.
    """
    if groups is None:
        return None
    if preparation_error is not None:
        print("[ACT Collection Instance Repair] Native FBX kept; optimization skipped:", preparation_error)
        return {"file": filepath, "error": preparation_error, "repair_error": True}
    repaired = None
    if plan is not None:
        try:
            repaired = repair_file(filepath, plan)
            print("[ACT Collection Instance Repair]", repaired)
        except Exception as exc:
            print("[ACT Collection Instance Repair] Native FBX kept; optimization skipped:", exc)
            return {"file": filepath, "error": str(exc), "repair_error": True}
    result = None
    if groups:
        try:
            result = fbx.optimize_file(filepath, groups)
            result["file"] = filepath
            print("[ACT Preserve Shared Meshes]", result)
        except Exception as exc:
            print("[ACT Preserve Shared Meshes] Previous FBX kept:", filepath, exc)
            result = {"file": filepath, "error": str(exc)}
    if repaired is not None:
        if result is None:
            result = {"file": filepath}
        result["repaired_models"] = repaired["repaired_models"]
        result["added_material_links"] = repaired["added_material_links"]
        result["repair_seconds"] = repaired["elapsed_seconds"]
        expected = {name: mats for name, (_, mats) in plan.items()}
        instances.audit_file(filepath, "repaired", expected)
    return result
