"""On-demand, read-only Blender ID user inspection.

The native ID map provides coverage; explicit RNA relationships add readable
locations. The returned report contains only Python strings/numbers, not
persistent Blender ID references. This is stored-reference analysis, not an
evaluation of the rendered or generated result.
"""
import json
from collections import defaultdict
from time import perf_counter

import bpy

from .data_block_graph import walk_users, path_to, union_users

MAX_ROOTS = 32
MAX_PATH_NODES = 24
MAX_ROOT_PATHS = 6

ICONS = {
    "Object": "OBJECT_DATA", "Mesh": "MESH_DATA", "Material": "MATERIAL",
    "Image": "IMAGE_DATA", "Texture": "TEXTURE", "Collection": "OUTLINER_COLLECTION",
    "Scene": "SCENE_DATA", "World": "WORLD", "Library": "LIBRARY_DATA_DIRECT",
    "Curve": "CURVE_DATA", "Armature": "ARMATURE_DATA", "Action": "ACTION",
    "Light": "LIGHT_DATA", "Camera": "CAMERA_DATA", "Key": "SHAPEKEY_DATA",
}
TERMINAL = {"Scene", "Screen", "WorkSpace", "WindowManager"}


def _get(owner, name, default=None):
    try:
        return getattr(owner, name, default)
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        return default


def _is_id(value):
    return isinstance(value, bpy.types.ID)


def id_type(item):
    return item.bl_rna.identifier


def type_label(item):
    return _get(item, "bl_idname", id_type(item)) if isinstance(item, bpy.types.NodeTree) else id_type(item)


def id_key(item):
    uid = _get(item, "session_uid", 0)
    if uid:
        return json.dumps([id_type(item), str(uid)], ensure_ascii=True)
    lib = _get(item, "library")
    return json.dumps([id_type(item), item.name, _get(lib, "filepath", ""), str(item.as_pointer())], ensure_ascii=True)


def _sort_key(item):
    return (type_label(item), item.name.casefold(), id_key(item))


def _embedded_tree(owner):
    tree = _get(owner, "node_tree")
    if isinstance(tree, bpy.types.NodeTree) and _get(tree, "is_embedded_data", False):
        return tree
    return None


def iter_ids():
    """Iterate actual ID collections; include embedded owner trees."""
    seen = set()
    for prop in bpy.data.bl_rna.properties:
        if prop.type != "COLLECTION":
            continue
        collection = _get(bpy.data, prop.identifier)
        if collection is None:
            continue
        for item in collection:
            if not _is_id(item) or item in seen:
                continue
            seen.add(item)
            yield item
            tree = _embedded_tree(item)
            if tree is not None and tree not in seen:
                seen.add(tree)
                yield tree
            if isinstance(item, bpy.types.Scene):
                master = item.collection
                if master not in seen:
                    seen.add(master)
                    yield master


def resolve_keys(keys, objects_only=False):
    wanted = set(keys)
    resolved = {}
    if not wanted:
        return resolved
    items = bpy.data.objects if objects_only else iter_ids()
    for item in items:
        key = id_key(item)
        if key in wanted:
            resolved[key] = item
            if len(resolved) == len(wanted):
                break
    return resolved


def _pointer_edges(struct, owner, prefix, add):
    """Read declared ID-valued RNA pointers, without following arbitrary RNA."""
    rna = _get(struct, "bl_rna")
    if rna is None:
        return
    for prop in rna.properties:
        if prop.type != "POINTER" or prop.identifier in {"rna_type", "id_data", "original"}:
            continue
        value = _get(struct, prop.identifier)
        if _is_id(value):
            add(value, owner, f"{prefix} / {prop.identifier}")


def _modifier_inputs(mod, owner, add):
    tree = mod.node_group
    if tree is None:
        return
    prefix = f"Modifier: {mod.name}"
    if bpy.app.version >= (5, 2, 0):
        inputs = _get(_get(mod, "properties"), "inputs")
        for item in tree.interface.items_tree:
            if item.item_type != "SOCKET" or item.in_out != "INPUT":
                continue
            value = _get(_get(inputs, item.identifier), "value")
            if _is_id(value):
                add(value, owner, f"{prefix} / Input: {item.name}")
    else:
        for item in tree.interface.items_tree:
            if item.item_type != "SOCKET" or item.in_out != "INPUT":
                continue
            try:
                value = mod.get(item.identifier)
            except (AttributeError, RuntimeError, TypeError):
                continue
            if _is_id(value):
                add(value, owner, f"{prefix} / Input: {item.name}")


def build_graph(roots=()):
    raw = bpy.data.user_map()
    ids = set(raw) | set(roots)
    for owners in raw.values():
        ids.update(owners)
    ids.update(iter_ids())
    embedded = {}
    for item in tuple(ids):
        tree = _embedded_tree(item)
        if tree is not None:
            embedded[tree] = item
            ids.add(tree)

    graph = defaultdict(set)
    labels = defaultdict(set)

    def add(source, owner, label=None):
        if not _is_id(source) or not _is_id(owner) or source == owner:
            return
        graph[source].add(owner)
        if label:
            labels[(source, owner)].add(label)

    # Embedded trees have no independently editable global ID. Normalize their
    # users to the owning material/world/scene, but retain an explicit edge
    # from the tree to its owner when the tree itself is inspected.
    for target, owners in raw.items():
        for owner in owners:
            add(target, embedded.get(owner, owner))
    for tree, owner in embedded.items():
        add(tree, owner, "Embedded node tree")

    for item in ids:
        library = _get(item, "library")
        if library is not None:
            add(library, item, "Linked from library")

        if isinstance(item, bpy.types.Object):
            add(item.data, item, "Object Data")
            add(item.parent, item, "Parent")
            add(item.instance_collection, item, "Collection Instance")
            for index, slot in enumerate(item.material_slots, 1):
                if slot.link == "OBJECT":
                    add(slot.material, item, f"Material Slot {index} (OBJECT)")
                elif item.data is not None:
                    add(slot.material, item.data, f"Material Slot {index} (DATA)")
            for mod in item.modifiers:
                _pointer_edges(mod, item, f"Modifier: {mod.name}", add)
                if mod.type == "NODES":
                    _modifier_inputs(mod, item, add)
            for constraint in item.constraints:
                _pointer_edges(constraint, item, f"Constraint: {constraint.name}", add)

        # Stored data slots, including orphan meshes and slots overridden by
        # object materials. This intentionally does not read polygon arrays.
        materials = _get(item, "materials")
        if materials is not None and not isinstance(item, bpy.types.Object):
            for index, material in enumerate(materials, 1):
                add(material, item, f"Material Slot {index} (DATA)")

        if isinstance(item, bpy.types.Collection):
            for child in item.children:
                add(child, item, "Child Collection (membership)")
            for obj in item.objects:
                add(obj, item, "Collection Membership")

        if isinstance(item, bpy.types.Scene):
            add(item.world, item, "World")
            add(item.camera, item, "Scene Camera")
            add(item.collection, item, "Scene Master Collection")
            add(_get(item, "compositing_node_group"), item, "Compositor")

        animation = _get(item, "animation_data")
        if animation is not None:
            add(animation.action, item, "Active Action")
            for track in animation.nla_tracks:
                for strip in track.strips:
                    add(_get(strip, "action"), item, f"NLA: {track.name} / {strip.name}")

    trees = {item for item in ids if isinstance(item, bpy.types.NodeTree)}
    for tree in trees:
        owner = embedded.get(tree, tree)
        for node in tree.nodes:
            prefix = f"Node: {node.name}"
            _pointer_edges(node, owner, prefix, add)
            for direction, sockets in (("Input", node.inputs), ("Output", node.outputs)):
                for socket in sockets:
                    value = _get(socket, "default_value")
                    if _is_id(value):
                        add(value, owner, f"{prefix} / {direction}: {socket.name}")
        for socket in tree.interface.items_tree:
            if socket.item_type == "SOCKET":
                value = _get(socket, "default_value")
                if _is_id(value):
                    add(value, owner, f"Interface: {socket.name}")
    return graph, labels


def describe(item):
    kind = type_label(item)
    icon = "NODETREE" if isinstance(item, bpy.types.NodeTree) else ICONS.get(kind, "DOT")
    library = _get(item, "library")
    flags = []
    if _get(item, "use_fake_user", False):
        flags.append("Fake User")
    if _get(item, "asset_data") is not None:
        flags.append("Asset")
    if library is not None:
        flags.append("Linked")
    if _get(item, "override_library") is not None:
        flags.append("Override")
    if not _get(item, "is_editable", True):
        flags.append("Read-only")
    if _get(item, "is_embedded_data", False):
        flags.append("Embedded")
    return {
        "key": id_key(item), "name": item.name, "kind": kind, "icon": icon,
        "users": int(_get(item, "users", 0)), "flags": flags,
        "library": _get(library, "filepath", ""),
        "filepath": _get(item, "filepath", "") if isinstance(item, (bpy.types.Image, bpy.types.Library)) else "",
        "packed": bool(_get(item, "packed_file")) if isinstance(item, bpy.types.Image) else False,
    }


def _object_location(objects, context):
    scenes = defaultdict(list)
    collections = defaultdict(set)
    for scene in bpy.data.scenes:
        for obj in scene.objects:
            if obj in objects:
                scenes[obj].append((id_key(scene), scene.name))
        for obj in scene.collection.objects:
            if obj in objects:
                collections[obj].add(scene.collection.name)
    for collection in bpy.data.collections:
        for obj in collection.objects:
            if obj in objects:
                collections[obj].add(collection.name)
    layer = context.view_layer
    layer_objects = set(layer.objects) if layer else set()
    result = {}
    for obj in objects:
        if obj not in layer_objects:
            status = "Outside active View Layer"
        elif not obj.visible_get(view_layer=layer):
            status = "Hidden"
        elif obj.hide_select:
            status = "Selection disabled"
        else:
            status = "Visible"
        result[obj] = {
            "status": status,
            "scenes": sorted(scenes.get(obj, ()), key=lambda pair: pair[1].casefold()),
            "collections": sorted(collections.get(obj, ()), key=str.casefold),
        }
    return result


def _edge_text(source, owner, labels, root):
    found = sorted(labels.get((source, owner), ()))
    if isinstance(root, bpy.types.Material) and isinstance(owner, bpy.types.Object) and owner.data == source:
        # A raw stored mesh reference may be overridden at the object level.
        if not any(slot.material == root for slot in owner.material_slots):
            found.append("Root material not in effective object slots")
    if not found:
        return "ID reference (location unknown)"
    return "; ".join(found[:6]) + (f"; +{len(found) - 6} more" if len(found) > 6 else "")


def inspect_users(roots, context):
    started = perf_counter()
    roots = list(dict.fromkeys(root for root in roots if _is_id(root)))
    if not roots:
        raise ValueError("Select a data-block first")
    if len(roots) > MAX_ROOTS:
        raise ValueError(f"Select at most {MAX_ROOTS} data-blocks per search")
    graph, labels = build_graph(roots)
    paths = walk_users(graph, roots, terminal=lambda item: id_type(item) in TERMINAL,
                       sort_key=_sort_key)
    direct = {owner for root in roots for owner in graph.get(root, ()) if owner != root}
    users = union_users(paths) | direct
    objects = {item for item in users if isinstance(item, bpy.types.Object)}
    locations = _object_location(objects, context)
    metadata = {item: describe(item) for item in users | set(roots)}
    rows = []
    for item in sorted(users, key=_sort_key):
        row = dict(metadata[item])
        row["direct"] = item in direct
        row["object"] = item in objects
        row["location"] = isinstance(item, (bpy.types.Collection, bpy.types.Scene))
        row.update(locations.get(item, {"status": "", "scenes": [], "collections": []}))
        row["paths"] = []
        row["root_count"] = 0
        for root, parents in paths.items():
            if item == root:
                continue
            path = path_to(parents, item)
            if not path and item in graph.get(root, ()):
                path = (root, item)
            if not path:
                continue
            row["root_count"] += 1
            if len(row["paths"]) >= MAX_ROOT_PATHS:
                continue
            clipped = len(path) > MAX_PATH_NODES
            # Keep the first nodes and destination, with an explicit gap.
            visible = path[:MAX_PATH_NODES] if clipped else path
            steps = []
            for i, node in enumerate(visible):
                info = metadata[node]
                steps.append((info["key"], info["name"], info["kind"],
                              _edge_text(visible[i - 1], node, labels, root) if i else "Root"))
            if clipped:
                steps.append(("", "... path truncated ...", "", ""))
                steps.append((row["key"], row["name"], row["kind"], ""))
            row["paths"].append(steps)
        rows.append(row)
    return {
        "roots": [metadata[root] for root in roots], "rows": rows,
        "direct_count": len(direct), "object_count": len(objects),
        "elapsed": perf_counter() - started,
    }
