"""File-wide, opt-in cleanup of numbered material and node group duplicates.

Use Blender's ID remapping rather than object selection or material slots.
Never force-unlink a remaining user. Verify node socket compatibility before
remapping and retain the source ID if validation fails.
"""
from datetime import datetime

import bpy

from . import duplicate_verifier


def _local_editable(id_block):
    return (id_block.library is None and id_block.override_library is None
            and getattr(id_block, "is_editable", True))


def _protected(id_block):
    return bool(id_block.use_fake_user or id_block.asset_data is not None)


def _group_signature(group):
    # Socket identifiers are used for group links and modifier values.
    return tuple(
        (item.identifier, item.name, item.in_out, item.bl_socket_idname,
         getattr(item, "hide_in_modifier", False),
         getattr(item, "hide_value", False),
         getattr(item, "default_input", None),
         getattr(item, "structure_type", None),
         getattr(item, "force_non_field", None),
         getattr(item, "attribute_domain", None),
         getattr(item, "layer_selection_field", None),
         getattr(item, "is_panel_toggle", None))
        for item in group.interface.items_tree if item.item_type == "SOCKET"
    )


def _depends_on(tree, target):
    pending = [tree]
    seen = set()
    while pending:
        current = pending.pop()
        if current == target:
            return True
        if current in seen:
            continue
        seen.add(current)
        for node in current.nodes:
            child = getattr(node, "node_tree", None)
            if child is not None and child not in seen:
                pending.append(child)
    return False


def _freeze_value(value):
    if value is None or isinstance(value, (bool, int, float, str, bytes, bpy.types.ID)):
        return value
    if hasattr(value, "to_list"):
        return tuple(value.to_list())
    if type(value).__module__ == "mathutils":
        return tuple(value)
    return tuple(value)


def _socket_state(sockets):
    return tuple(
        (socket.identifier, socket.bl_idname,
         _freeze_value(socket.default_value) if hasattr(socket, "default_value") else None)
        for socket in sockets
    )


def _link_state(tree, node):
    ranks = duplicate_verifier._multi_input_ranks(tree)
    links = []
    for link in tree.links:
        if link.from_node == node or link.to_node == node:
            links.append((link.from_node.name, link.from_socket.identifier,
                          link.to_node.name, link.to_socket.identifier,
                          getattr(link, "is_muted", False),
                          ranks.get(link.as_pointer(), 0)))
    return tuple(sorted(links))


def _group_node_state(tree, node):
    return (_socket_state(node.inputs), _socket_state(node.outputs),
            _link_state(tree, node))


def _group_users(owners, old, modifiers):
    """Find direct node instances and modifiers whose values must survive."""
    trees = set()
    for owner in owners:
        if isinstance(owner, bpy.types.NodeTree):
            trees.add(owner)
        tree = getattr(owner, "node_tree", None)
        if isinstance(tree, bpy.types.NodeTree):
            trees.add(tree)
    node_states = []
    for tree in trees:
        for node in tree.nodes:
            if getattr(node, "node_tree", None) == old:
                node_states.append((tree, node, _group_node_state(tree, node)))
    return node_states, modifiers.get(old, ())


def _modifier_index():
    index = {}
    for obj in bpy.data.objects:
        for modifier in obj.modifiers:
            if modifier.type == "NODES" and modifier.node_group is not None:
                index.setdefault(modifier.node_group, []).append((obj, modifier))
    return index


def _selection_scope(selected, keep_protected):
    """Return reachable IDs and IDs exclusively owned by the selected objects.

    Use the user graph for both materials and nested groups. Shared owners
    are never edited in place; no mesh or node group is duplicated to isolate
    the selection. Embedded shader trees belong to their material.
    """
    selected = set(selected)
    data_ids = {obj.data for obj in selected if obj.data is not None}
    tracked = set(bpy.data.materials) | set(bpy.data.node_groups) | data_ids
    if not tracked:
        return selected, selected
    raw = bpy.data.user_map(subset=tuple(tracked))
    embedded = {mat.node_tree: mat for mat in bpy.data.materials if mat.node_tree is not None}
    users = {item: {embedded.get(owner, owner) for owner in raw.get(item, ())}
             for item in tracked}
    # Explicitly account for shared object data, including other scenes.
    for obj in bpy.data.objects:
        if obj.data in data_ids:
            users[obj.data].add(obj)

    reachable = set(selected)
    exclusive = {obj for obj in selected if _local_editable(obj)}
    # A material or node group can be reachable through a shared parent;
    # reachability alone is not permission to remap all its users.
    for obj in selected:
        reachable.update(slot.material for slot in obj.material_slots if slot.material is not None)
        reachable.update(mod.node_group for mod in obj.modifiers
                         if mod.type == "NODES" and mod.node_group is not None)
        if obj.data is not None:
            reachable.add(obj.data)
    while True:
        before = (len(reachable), len(exclusive))
        for item, owners in users.items():
            if owners & reachable:
                reachable.add(item)
            if (owners and owners <= exclusive and _local_editable(item)
                    and not (keep_protected and _protected(item))):
                exclusive.add(item)
        if before == (len(reachable), len(exclusive)):
            return reachable, exclusive


def _remap_selected_direct(old, original, kind, selected, exclusive,
                           modifier_snapshot, modifier_restore):
    """Handle selected direct references when the duplicate also has outside users."""
    changed = 0
    for obj in selected:
        if not _local_editable(obj):
            continue
        if kind == "materials":
            for slot in obj.material_slots:
                if slot.material != old:
                    continue
                if slot.link == "DATA" and obj.data not in exclusive:
                    continue  # Shared mesh: changing this slot would affect other objects.
                slot.material = original
                changed += 1
        else:
            for modifier in obj.modifiers:
                if modifier.type != "NODES" or modifier.node_group != old:
                    continue
                if len(getattr(modifier, "bakes", ())):
                    continue
                if modifier_snapshot is None or modifier_restore is None:
                    continue
                try:
                    state = modifier_snapshot(modifier)
                except Exception as exc:
                    print(f"[ACT] Skipped {obj.name}/{modifier.name}: {exc}", flush=True)
                    continue
                try:
                    modifier.node_group = original
                    modifier_restore(modifier, state)
                    if modifier.node_group != original:
                        raise RuntimeError("modifier was not remapped")
                except Exception as exc:
                    try:
                        modifier.node_group = old
                        modifier_restore(modifier, state)
                    except Exception as rollback_exc:
                        raise RuntimeError(f"{obj.name}/{modifier.name}: rollback failed: {rollback_exc}") from exc
                    print(f"[ACT] Skipped {obj.name}/{modifier.name}: {exc}", flush=True)
                    continue
                changed += 1
    return changed


def _prepare_originals(datablocks, kind, reachable=None, can_rename=None):
    """Use the existing lowest-suffix restoration logic separately by tree type."""
    local = [item for item in datablocks if _local_editable(item)
             and (reachable is None or item in reachable)]
    originals = {}
    restored = 0
    if kind == "materials":
        found, restored = duplicate_verifier.resolve_duplicate_originals(datablocks, local, can_rename=can_rename)
        originals.update({(None, name): item for name, item in found.items()})
    else:
        types = sorted({item.bl_idname for item in local})
        for tree_type in types:
            found, count = duplicate_verifier.resolve_duplicate_originals(
                datablocks, local, tree_type=tree_type, can_rename=can_rename)
            originals.update({(tree_type, name): item for name, item in found.items()})
            restored += count
    return originals, restored


def _key(item, kind):
    return (None if kind == "materials" else item.bl_idname,
            duplicate_verifier.duplicate_base_name(item.name))


def _safe_remove(datablocks, old, keep_protected):
    # A fake user is counted as a user. Only clear it after successful remap.
    if not keep_protected and old.use_fake_user and old.users <= 1:
        old.use_fake_user = False
    if old.users != 0:
        return False, f"{old.users} remaining users"
    if keep_protected and _protected(old):
        return False, "protected asset or fake user"
    datablocks.remove(old, do_unlink=False)
    return True, ""


def run_cleanup(operator, context, kind, verify=True, keep_protected=True,
                modifier_snapshot=None, modifier_restore=None, only_selected=False):
    """Clean the blend file or only dependencies of selected objects."""
    started = datetime.now()
    groups = kind == "node_groups"
    datablocks = bpy.data.node_groups if groups else bpy.data.materials
    label = "Node Groups" if groups else "Materials"
    selected = list(context.selected_objects) if only_selected else []
    if only_selected and not selected:
        operator.report({"WARNING"}, "Only Selected: select at least one object")
        return {"CANCELLED"}
    scope_label = f"{len(selected)} selected objects" if only_selected else "entire blend file"
    print(f"[ACT] Cleanup {label}: {scope_label}, verify={verify}, "
          f"keep_protected={keep_protected}", flush=True)
    reachable, exclusive = _selection_scope(selected, keep_protected) if only_selected else (None, None)
    can_rename = (lambda item: item in exclusive) if only_selected else None
    originals, restored = _prepare_originals(datablocks, kind, reachable, can_rename)
    pending = [item for item in datablocks
               if duplicate_verifier.duplicate_base_name(item.name) is not None
               and (not only_selected or item in reachable)
               and originals.get(_key(item, kind)) != item]
    checked = len(pending)
    deleted = remapped = retained = 0
    reasons = {}
    fatal = None

    # A verified parent can become equivalent after its nested duplicate is
    # remapped. Retry remaining candidates until no further progress is made.
    while pending:
        next_pending = []
        progress = False
        if only_selected:
            reachable, exclusive = _selection_scope(selected, keep_protected)
        owners_map = bpy.data.user_map(subset=tuple(pending))
        modifiers = _modifier_index() if groups else {}
        verifier = duplicate_verifier.DuplicateVerifier() if verify else None
        # Defer deletion until the end of the pass to keep the owner map valid.
        removal = []
        for old in pending:
            old_name = old.name
            original = originals.get(_key(old, kind))
            reason = None
            partial = only_selected and old not in exclusive
            if only_selected and old not in reachable:
                reasons.pop(old, None)
                continue
            if not _local_editable(old):
                reason = "linked, overridden or read-only duplicate"
            elif original is None or original == old:
                reason = "no same-type original"
            elif not _local_editable(original):
                reason = "original is linked, overridden or read-only"
            elif keep_protected and _protected(old):
                reason = "protected asset or fake user"
            else:
                owners = owners_map.get(old, set())
                if not partial and any(not _local_editable(owner) for owner in owners):
                    reason = "has linked, overridden or read-only users"
                elif groups:
                    try:
                        if _group_signature(old) != _group_signature(original):
                            reason = "incompatible socket interface"
                        elif _depends_on(original, old):
                            reason = "replacement would create a recursive group"
                    except Exception as exc:
                        reason = f"cannot verify group interface: {exc}"
                if reason is None and verify:
                    match, detail = verifier.compare(original, old)
                    if not match:
                        reason = detail

            if reason is None and partial:
                try:
                    changed = _remap_selected_direct(
                        old, original, kind, selected, exclusive,
                        modifier_snapshot, modifier_restore)
                except Exception as exc:
                    fatal = f"{old_name}: {exc}"
                    reasons[old] = f"selected remap failed: {exc}"
                    print(f"[ACT] ERROR: {fatal}. Use Undo to revert this cleanup.", flush=True)
                    break
                if changed:
                    remapped += 1
                    progress = True
                    reasons.pop(old, None)
                    print(f"[ACT] {label}: {old_name} -> {original.name} ({changed} selected references)", flush=True)
                    if old.users > int(bool(old.use_fake_user)):
                        retained += 1
                        print(f"[ACT] Retained {old_name}: shared or unselected users", flush=True)
                    else:
                        removal.append((old, old_name))
                    if verify:
                        verifier = duplicate_verifier.DuplicateVerifier()
                    continue
                reason = "shared owner or non-selected users; no safe selected direct reference"

            node_states = []
            mod_states = []
            if reason is None and groups:
                try:
                    node_states, group_modifiers = _group_users(owners, old, modifiers)
                    for obj, modifier in group_modifiers:
                        if not _local_editable(obj):
                            raise ValueError("read-only modifier owner")
                        if len(getattr(modifier, "bakes", ())):
                            raise ValueError("modifier has bake/simulation entries")
                        if modifier_snapshot is None or modifier_restore is None:
                            raise ValueError("modifier preservation unavailable")
                        mod_states.append((obj, modifier, modifier_snapshot(modifier)))
                except Exception as exc:
                    reason = f"cannot preserve group users: {exc}"

            if reason is not None:
                reasons[old] = reason
                next_pending.append(old)
                continue

            # Native remap covers DATA/OBJECT materials, node sockets, nested
            # shader/geometry/compositor groups and users outside the view layer.
            try:
                if owners or old.users > int(bool(old.use_fake_user)):
                    old.user_remap(original)
                    remapped += 1
                if groups:
                    for obj, modifier, values in mod_states:
                        if modifier.node_group != original:
                            raise RuntimeError(f"modifier not remapped: {obj.name}/{modifier.name}")
                        modifier_restore(modifier, values)
                    for tree, node, state in node_states:
                        if node.node_tree != original or _group_node_state(tree, node) != state:
                            raise RuntimeError(f"group node sockets/links changed: {tree.name}/{node.name}")
            except Exception as exc:
                # A file-wide remap cannot safely be reversed by remapping
                # original -> old (that would change pre-existing users).
                # Leave the source ID intact, stop, and make the whole action undoable.
                fatal = f"{old_name}: {exc}"
                reasons[old] = f"remap validation failed: {exc}"
                print(f"[ACT] ERROR: {fatal}. Use Undo to revert this cleanup.", flush=True)
                next_pending.append(old)
                break

            print(f"[ACT] {label}: {old_name} -> {original.name}", flush=True)
            reasons.pop(old, None)
            removal.append((old, old_name))
            progress = True
            # Nested tree remaps can modify any previously cached signature.
            if verify:
                verifier = duplicate_verifier.DuplicateVerifier()

        # If validation failed, do not delete any remapped source from this pass.
        if fatal is not None:
            retained += len(removal)
            break
        for old, old_name in removal:
            try:
                removed, reason = _safe_remove(datablocks, old, keep_protected)
                if removed:
                    deleted += 1
                    print(f"[ACT] Removed duplicate: {old_name}", flush=True)
                else:
                    retained += 1
                    print(f"[ACT] Retained {old_name}: {reason}", flush=True)
            except (RuntimeError, TypeError, AttributeError) as exc:
                retained += 1
                print(f"[ACT] Retained {old_name}: {exc}", flush=True)

        if not progress:
            break
        pending = next_pending

    for old, reason in reasons.items():
        print(f"[ACT] Skipped {old.name}: {reason}", flush=True)
    elapsed = (datetime.now() - started).total_seconds()
    print(f"[ACT] Cleanup {label}: checked={checked}, remapped={remapped}, "
          f"removed={deleted}, restored_originals={restored}, retained={retained}, "
          f"skipped={len(reasons)}, time={elapsed:.3f}s", flush=True)
    if fatal is not None:
        operator.report({"WARNING"}, "Remap validation failed. Use Undo and check System Console.")
    else:
        operator.report({"INFO"}, f"Removed {deleted} duplicates; restored {restored} originals; "
                        f"retained {retained}; skipped {len(reasons)}")
    return {"FINISHED"}
