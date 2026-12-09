# SPDX-License-Identifier: GPL-3.0-or-later
"""Synchronize local Collection Instance names without changing their data."""
import re
import uuid


def is_local_instance(obj):
    return (obj.type == 'EMPTY' and obj.instance_type == 'COLLECTION'
            and obj.instance_collection is not None and obj.library is None
            and obj.override_library is None)


def plan_instance_renames(objects, targets=None):
    """Reserve unchanged names first, then allocate Blender-style suffixes."""
    targets = None if targets is None else set(targets)
    pending, used = [], set()
    for obj in objects:
        if (targets is None or obj in targets) and is_local_instance(obj):
            base = obj.instance_collection.name
            if not re.fullmatch(re.escape(base) + r'(?:\.[0-9]{3,})?', obj.name):
                pending.append((obj, obj.name, base))
                continue
        used.add(obj.name)

    plan, next_index = [], {}
    for obj, old, base in sorted(pending, key=lambda row: row[1]):
        name = base
        if name in used:
            index = next_index.get(base, 1)
            while f'{base}.{index:03d}' in used:
                index += 1
            name = f'{base}.{index:03d}'
            next_index[base] = index + 1
        used.add(name)
        plan.append((obj, old, name))
    return plan


def sync_instance_names(objects, targets=None):
    """Apply the plan in two phases so swapped names cannot collide."""
    objects = list(objects)
    plan = plan_instance_renames(objects, targets)
    if not plan:
        return []
    reserved = {obj.name for obj in objects} | {new for _, _, new in plan}

    def assign(obj, name):
        obj.name = name
        if obj.name != name:
            raise RuntimeError(f'Blender could not assign the exact name {name!r}')

    def move_to_temporary(obj):
        while True:
            name = '__ACT_CI_' + uuid.uuid4().hex
            if name not in reserved:
                break
        reserved.add(name)
        assign(obj, name)

    try:
        for obj, _, _ in plan:
            move_to_temporary(obj)
        for obj, _, new in plan:
            assign(obj, new)
    except Exception as exc:
        try:
            for obj, _, _ in plan:
                move_to_temporary(obj)
            for obj, old, _ in plan:
                assign(obj, old)
        except Exception as rollback:
            raise RuntimeError(f'Rename failed and original names could not be restored: {rollback}') from exc
        raise RuntimeError(f'Rename cancelled; original names restored: {exc}') from exc
    return plan
