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


class Unverified(Exception):
    pass


# Ignore editor layout/selection, not evaluation properties such as mute.
_NODE_UI = {
    "location", "location_absolute", "width", "width_hidden", "height",
    "dimensions", "select", "color", "use_custom_color", "label",
    "show_options", "show_preview", "show_texture", "hide",
}
_SOCKET_UI = {"select", "hide", "display_shape"}
_ID_METADATA = {prop.identifier for prop in bpy.types.ID.bl_rna.properties}


def _custom_properties(value, stack):
    # Most non-ID RNA structures do not support custom properties.
    try:
        keys = tuple(value.keys())
    except (AttributeError, TypeError):
        return ()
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
    pointer = value.as_pointer()
    if pointer in stack or len(stack) > 32:
        raise Unverified("recursive or excessively deep RNA")
    stack.add(pointer)
    try:
        result = []
        for prop in value.bl_rna.properties:
            key = prop.identifier
            if key in {"rna_type", "id_data"} or key in skip or key.startswith("bl_"):
                continue
            item = getattr(value, key)
            if prop.type == "COLLECTION":
                frozen = tuple(_value(entry, stack) for entry in item)
            elif getattr(prop, "is_array", False):
                frozen = tuple(_value(entry, stack) for entry in item)
            else:
                frozen = _value(item, stack)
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


def _link_signature(link):
    if not link.from_node or not link.to_node or not link.from_socket or not link.to_socket:
        raise Unverified("incomplete node link")
    return (
        link.from_node.name, _socket_index(link.from_node.outputs, link.from_socket),
        link.to_node.name, _socket_index(link.to_node.inputs, link.to_socket),
        link.is_muted, link.is_valid,
        getattr(link, "multi_input_sort_id", 0) if link.to_socket.is_multi_input else 0,
    )


def _tree_parts(tree):
    _check_id(tree)
    # Root tree name/ID bookkeeping is irrelevant; external ID references in
    # nodes are checked by identity. Interface socket defaults are compared.
    settings = _rna(tree, set(), _ID_METADATA | {
        "nodes", "links", "interface", "view_center", "active_input",
        "active_output", "active_node", "grease_pencil", "annotation",
    })
    interface = tuple(
        (item.item_type, item.index, _rna(item, set(), {"interface_items", "select"}))
        for item in tree.interface.items_tree
    )
    nodes = tuple(_node_signature(node) for node in sorted(tree.nodes, key=lambda n: n.name))
    links = tuple(sorted(_link_signature(link) for link in tree.links))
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
            return False, "unverified: " + (error_a or error_b)
        for (section, left), (_, right) in zip(a, b):
            if left != right:
                return False, section + " differ"
        return True, "verified RNA and graph match"
