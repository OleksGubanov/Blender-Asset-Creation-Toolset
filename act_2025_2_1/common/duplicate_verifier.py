"""Conservative RNA comparison for the opt-in verified duplicate cleanup tools.

This is not a graph-isomorphism solver or a proof of equal evaluated output.
Different referenced datablocks, animation, custom/script nodes and unreadable
RNA are deliberately treated as unverified. Only names with numeric suffixes
are considered by the callers.
"""
import re
import bpy


def duplicate_base_name(name):
    base = re.sub(r"(?:\.[0-9]{3,})+$", "", name)
    return base if base and base != name else None


def resolve_duplicate_originals(datablocks, used, tree_type=None, can_rename=None):
    """Resolve numbered families used by the selection; promote a missing original.

    Scan all same-type datablocks for the smallest numeric suffix, but only
    promote families referenced by selected objects. Renaming is file-wide;
    replacement and deletion remain the responsibility of each operator.
    """
    def matches_type(item):
        return tree_type is None or getattr(item, "bl_idname", None) == tree_type

    def editable_local(item):
        return (item.library is None and item.override_library is None
                and getattr(item, "is_editable", True))

    families = {duplicate_base_name(item.name) for item in used
                if item is not None and matches_type(item)}
    families.discard(None)
    if not families:
        return {}, 0

    exact = {}
    numbered = {}
    occupied = set()
    for item in datablocks:
        name = item.name
        if name in families and item.library is None:
            occupied.add(name)
        if not matches_type(item):
            continue
        if name in families:
            exact.setdefault(name, []).append(item)
            continue
        base = duplicate_base_name(name)
        if base in families and editable_local(item):
            suffix = tuple(int(part) for part in name[len(base) + 1:].split("."))
            numbered.setdefault(base, []).append((suffix, name, item))

    originals = {}
    promoted = 0
    for base in sorted(families):
        existing = exact.get(base, ())
        if existing:
            originals[base] = next((item for item in existing if item.library is None),
                                   existing[0])
            continue
        if base in occupied:
            print(f"[ACT] Cannot restore original {base}: name occupied by another datablock type", flush=True)
            continue
        candidates = numbered.get(base, ())
        if not candidates:
            print(f"[ACT] Cannot restore original {base}: no editable local candidate", flush=True)
            continue
        _, old_name, original = min(candidates, key=lambda entry: (entry[0], entry[1]))
        if can_rename is not None and not can_rename(original):
            # The lowest numbered original can be used without renaming a
            # datablock that is outside the selected-object scope.
            originals[base] = original
            print(f"[ACT] Using {old_name} as original without renaming (outside selection)", flush=True)
            continue
        try:
            original.name = base
            if original.name != base:
                actual_name = original.name
                original.name = old_name
                print(f"[ACT] Cannot restore original {base}: Blender assigned {actual_name}", flush=True)
                continue
        except (RuntimeError, TypeError, AttributeError) as exc:
            print(f"[ACT] Cannot restore original {base}: {exc}", flush=True)
            continue
        originals[base] = original
        promoted += 1
        print(f"[ACT] Restored original: {old_name} -> {base}", flush=True)
    return originals, promoted


class Unverified(Exception):
    pass


# Ignore editor layout/selection, not evaluation properties such as mute.
_NODE_UI = {
    "location", "location_absolute", "width", "width_hidden", "height",
    "dimensions", "select", "color", "use_custom_color", "label",
    "show_options", "show_preview", "show_texture", "hide",
    # Node identifier is local to each tree; links and zone pairings use names.
    "identifier", "parent", "warning_propagation", "show_expanded",
}
_SOCKET_UI = {
    "select", "hide", "display_shape", "show_expanded", "pin_gizmo",
    "label", "description", "is_icon_visible", "is_inactive", "is_visible",
    "is_unavailable",
}
_INTERFACE_UI = {"select", "description", "default_closed", "menu_expanded", "optional_label"}
_ID_METADATA = {prop.identifier for prop in bpy.types.ID.bl_rna.properties}


def _custom_properties(value, stack):
    # Most non-ID RNA structures do not support custom properties.
    try:
        keys = tuple(value.keys())
    except (AttributeError, TypeError):
        return ()
    except RuntimeError as exc:
        if "idpropert" in str(exc).lower() and "support" in str(exc).lower():
            return ()
        raise
    return tuple((key, _value(value[key], stack)) for key in sorted(keys))


def _value(value, stack):
    if value is None or isinstance(value, (bool, int, float, str, bytes)):
        return value
    if isinstance(value, bpy.types.ID):
        # In particular, do NOT compare images just by filepath or groups just
        # by their names. Different referenced IDs are conservatively distinct.
        return ("ID", value.bl_rna.identifier, value.as_pointer())
    if isinstance(value, bpy.types.Node):
        return ("NODE_REF", value.name)
    if isinstance(value, bpy.types.NodeSocket):
        return ("SOCKET_REF", value.node.name, value.is_output, value.identifier)
    if isinstance(value, bpy.types.NodeTreeInterfaceItem):
        return ("INTERFACE_REF", value.item_type, value.index)
    if isinstance(value, (set, frozenset)):
        return tuple(sorted(_value(item, stack) for item in value))
    if isinstance(value, dict):
        return tuple((key, _value(item, stack)) for key, item in sorted(value.items()))
    if hasattr(value, "bl_rna"):
        return _rna(value, stack)
    if hasattr(value, "to_dict"):
        return _value(value.to_dict(), stack)
    if hasattr(value, "to_list"):
        return _value(value.to_list(), stack)
    if isinstance(value, (tuple, list)) or type(value).__module__ == "mathutils":
        return tuple(_value(item, stack) for item in value)
    if type(value).__name__ in {"bpy_prop_array", "bpy_prop_collection",
                               "bpy_prop_collection_idprop", "IDPropertyArray"}:
        return tuple(_value(item, stack) for item in value)
    raise Unverified("unsupported value type: " + type(value).__name__)


def _rna(value, stack, skip=()):
    # An embedded RNA struct (e.g. ColorMapping.color_ramp) can start at
    # its parent's address. A cycle repeats both the address and RNA type.
    pointer = (value.as_pointer(), value.bl_rna.identifier)
    if pointer in stack or len(stack) > 32:
        raise Unverified("recursive or excessively deep RNA")
    stack.add(pointer)
    try:
        result = []
        for prop in value.bl_rna.properties:
            key = prop.identifier
            if key in {"rna_type", "id_data"} or key in skip or key.startswith("bl_"):
                continue
            try:
                item = getattr(value, key)
                if prop.type == "COLLECTION":
                    frozen = tuple(_value(entry, stack) for entry in item)
                elif getattr(prop, "is_array", False):
                    frozen = tuple(_value(entry, stack) for entry in item)
                else:
                    frozen = _value(item, stack)
            except Exception as exc:
                raise Unverified(f"{value.bl_rna.identifier}.{key}: {exc}") from exc
            result.append((key, frozen))
        return (value.bl_rna.identifier, tuple(result), _custom_properties(value, stack))
    finally:
        stack.remove(pointer)


def _check_id(value):
    if getattr(value, "animation_data", None) is not None:
        raise Unverified("animation or drivers present")
    if value.library is not None or value.override_library is not None:
        raise Unverified("linked or overridden datablock")


def _socket_signature(socket):
    return (socket.bl_idname, socket.identifier,
            _rna(socket, set(), _SOCKET_UI | {"node", "links", "is_linked"}))


def _node_signature(node):
    if (node.type in {"CUSTOM", "SCRIPT", "UNDEFINED"}
            or node.bl_idname in {"ShaderNodeScript", "GeometryNodeScript"}):
        raise Unverified("custom or script node: " + node.bl_idname)
    return (
        node.name, node.bl_idname,
        _rna(node, set(), _NODE_UI | {"inputs", "outputs", "internal_links"}),
        tuple(_socket_signature(socket) for socket in node.inputs),
        tuple(_socket_signature(socket) for socket in node.outputs),
    )


def _socket_index(sockets, target):
    for index, socket in enumerate(sockets):
        if socket == target:
            return index
    raise Unverified("link socket not found")


def _link_signature(link, ranks):
    if not link.from_node or not link.to_node or not link.from_socket or not link.to_socket:
        raise Unverified("incomplete node link")
    return (
        link.from_node.name, _socket_index(link.from_node.outputs, link.from_socket),
        link.to_node.name, _socket_index(link.to_node.inputs, link.to_socket),
        link.is_muted, link.is_valid,
        ranks.get(link.as_pointer(), 0),
    )


def _multi_input_ranks(tree):
    # Only relative order is semantic; Blender may allocate different sort IDs.
    buckets = {}
    ranks = {}
    for link in tree.links:
        if link.to_socket and link.to_socket.is_multi_input:
            key = (link.to_node.name, _socket_index(link.to_node.inputs, link.to_socket))
            buckets.setdefault(key, []).append(link)
    for links in buckets.values():
        ordered = sorted(links, key=lambda link: link.multi_input_sort_id)
        ids = [link.multi_input_sort_id for link in ordered]
        if len(set(ids)) != len(ids):
            raise Unverified("ambiguous multi-input link order")
        for rank, link in enumerate(ordered):
            ranks[link.as_pointer()] = rank
    return ranks


def _tree_parts(tree):
    _check_id(tree)
    # Root tree name/ID bookkeeping is irrelevant; external ID references in
    # nodes are checked by identity. Interface socket defaults are compared.
    settings = _rna(tree, set(), _ID_METADATA | {
        "nodes", "links", "interface", "view_center", "active_input",
        "active_output", "active_node", "grease_pencil", "annotation",
        "description", "default_group_node_width",
    })
    interface = tuple(
        (item.item_type, item.index, getattr(item, "bl_socket_idname", None),
         _rna(item, set(), _INTERFACE_UI | {"interface_items"}))
        for item in tree.interface.items_tree
    )
    nodes = tuple(_node_signature(node) for node in sorted(tree.nodes, key=lambda n: n.name))
    ranks = _multi_input_ranks(tree)
    links = tuple(sorted(_link_signature(link, ranks) for link in tree.links))
    return (("tree type", tree.bl_idname), ("tree settings", settings),
            ("interface", interface), ("nodes", nodes), ("links", links))


def _material_parts(material):
    _check_id(material)
    # Engine/viewport settings, material index, custom properties, etc.
    settings = _rna(material, set(), _ID_METADATA | {
        "node_tree", "texture_paint_images", "texture_paint_slots",
        "paint_active_slot", "paint_clone_slot", "preview_render_type",
    })
    return (("material settings", settings),
            ("node tree", _tree_parts(material.node_tree) if material.node_tree else None))


def _short(value):
    result = repr(value)
    return result if len(result) <= 100 else result[:97] + "..."


def _first_difference(left, right, path):
    """Locate the first actual difference without dumping whole node graphs."""
    if left == right:
        return None
    if isinstance(left, tuple) and isinstance(right, tuple):
        if len(left) != len(right):
            return f"{path}: count {len(left)} != {len(right)}"
        # (property_name, value) or (section_name, value)
        if len(left) == 2 and isinstance(left[0], str) and left[0] == right[0]:
            return _first_difference(left[1], right[1], f"{path}.{left[0]}")
        # Node signature or RNA signature: include the name/type in the path.
        if len(left) in {3, 5} and isinstance(left[0], str) and left[0] == right[0]:
            path = f"{path}.{left[0]}"
        for index, (a, b) in enumerate(zip(left, right)):
            if a != b:
                return _first_difference(a, b, f"{path}[{index}]")
    return f"{path}: {_short(left)} != {_short(right)}"


class DuplicateVerifier:
    """Cache results for repeated candidates during one operator invocation."""

    def __init__(self):
        self._cache = {}

    def _parts(self, datablock):
        key = datablock.as_pointer()
        if key not in self._cache:
            try:
                parts = (_material_parts(datablock) if isinstance(datablock, bpy.types.Material)
                         else _tree_parts(datablock))
                self._cache[key] = (parts, None)
            except Exception as exc:
                self._cache[key] = (None, str(exc) or type(exc).__name__)
        return self._cache[key]

    def compare(self, original, duplicate):
        """Return (verified_equal, reason); fail closed on unsupported RNA."""
        if type(original) != type(duplicate):
            return False, "different datablock types"
        a, error_a = self._parts(original)
        b, error_b = self._parts(duplicate)
        if error_a or error_b:
            name = original.name if error_a else duplicate.name
            return False, f"unverified {name}: {error_a or error_b}"
        for (section, left), (_, right) in zip(a, b):
            if left != right:
                return False, _first_difference(left, right, section)
        return True, "verified RNA and graph match"
